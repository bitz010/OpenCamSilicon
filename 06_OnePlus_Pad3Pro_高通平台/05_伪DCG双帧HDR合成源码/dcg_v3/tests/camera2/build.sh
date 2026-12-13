#!/bin/bash
set -euo pipefail
SOURCE=<PROJECT_ROOT>/dcg_v3/tests/camera2
BUILD=$(mktemp -d /tmp/dcg-camera2.XXXXXX)
trap 'rm -rf "$BUILD"' EXIT
mkdir -p "$BUILD/classes" "$BUILD/gen"
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
aapt2 link -o "$BUILD/base.apk" -I "$JAR" --manifest "$SOURCE/AndroidManifest.xml"
javac -source 8 -target 8 -cp "$JAR" -d "$BUILD/classes" "$SOURCE/ProbeActivity.java"
dalvik-exchange --dex --min-sdk-version=26 --output="$BUILD/classes.dex" "$BUILD/classes"
(cd "$BUILD" && zip -q -u base.apk classes.dex)
zipalign -f -p 4 "$BUILD/base.apk" "$SOURCE/../../build/camera2-validation.apk"
apksigner sign --ks <LOCAL_MOUNT>/debug.keystore --ks-pass pass:android --key-pass pass:android --ks-key-alias debug "$SOURCE/../../build/camera2-validation.apk"
apksigner verify "$SOURCE/../../build/camera2-validation.apk"
