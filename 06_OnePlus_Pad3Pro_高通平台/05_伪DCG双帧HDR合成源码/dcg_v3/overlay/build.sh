#!/bin/bash
set -euo pipefail
SOURCE=<PROJECT_ROOT>/dcg_v3/overlay
OUTPUT=${DCG_OVERLAY_OUTPUT:-$SOURCE/../module/overlay.apk}
BUILD=$(mktemp -d /tmp/dcg-overlay.XXXXXX)
trap 'rm -rf "$BUILD"' EXIT
mkdir -p "$BUILD/classes"
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
aapt2 link -o "$BUILD/base.apk" -I "$JAR" --manifest "$SOURCE/AndroidManifest.xml"
javac -source 8 -target 8 -cp "$JAR" -d "$BUILD/classes" "$SOURCE/ControlActivity.java" "$SOURCE/RatioService.java" "$SOURCE/PendingControls.java"
dalvik-exchange --dex --min-sdk-version=26 --output="$BUILD/classes.dex" "$BUILD/classes"
(cd "$BUILD" && zip -q -u base.apk classes.dex)
zipalign -f -p 4 "$BUILD/base.apk" "$OUTPUT"
apksigner sign --ks <LOCAL_MOUNT>/debug.keystore --ks-pass pass:android --key-pass pass:android --ks-key-alias debug "$OUTPUT"
apksigner verify "$OUTPUT"
sha256sum "$OUTPUT" | cut -d ' ' -f 1 > "$OUTPUT.sha256"
