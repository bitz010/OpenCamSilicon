#!/bin/bash
set -e

WORK_DIR="/tmp/dcg_build"
rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR/gen" "$WORK_DIR/classes"

echo "[1/6] Compiling resources with aapt2..."
aapt2 compile --dir <PROJECT_ROOT>/app/src/main/res -o "$WORK_DIR/res.zip"

echo "[2/6] Linking APK with aapt2..."
aapt2 link \
    -o "$WORK_DIR/base.apk" \
    -I /usr/lib/android-sdk/platforms/android-23/android.jar \
    --manifest <PROJECT_ROOT>/app/src/main/AndroidManifest.xml \
    "$WORK_DIR/res.zip" \
    --java "$WORK_DIR/gen" \
    --auto-add-overlay

echo "[3/6] Compiling Java classes with javac (targeting Java 8 bytecode)..."
javac -source 8 -target 8 \
    -cp "/usr/lib/android-sdk/platforms/android-23/android.jar:$WORK_DIR/gen" \
    -d "$WORK_DIR/classes" \
    <PROJECT_ROOT>/app/src/main/java/com/simulated/dcg/*.java \
    "$WORK_DIR/gen/com/simulated/dcg/R.java"

echo "[4/6] Converting class files to DEX with dalvik-exchange..."
dalvik-exchange --dex --min-sdk-version=26 --output="$WORK_DIR/classes.dex" "$WORK_DIR/classes"

echo "[5/6] Packaging DEX and native libraries..."
cd "$WORK_DIR"
mkdir -p lib/arm64-v8a
cp <PROJECT_ROOT>/app/src/main/libs/arm64-v8a/libdcg_engine.so lib/arm64-v8a/
zip -u base.apk classes.dex lib/arm64-v8a/libdcg_engine.so

echo "[6/6] Zipaligning and signing APK with apksigner (v2/v3 scheme)..."
zipalign -f -p 4 base.apk <PROJECT_ROOT>/dcg_benchmark.apk

apksigner sign --ks <LOCAL_MOUNT>/debug.keystore --ks-pass pass:android --key-pass pass:android \
    --ks-key-alias debug <PROJECT_ROOT>/dcg_benchmark.apk

apksigner verify -v <PROJECT_ROOT>/dcg_benchmark.apk

echo "BUILD SUCCESSFUL! Generated: <PROJECT_ROOT>/dcg_benchmark.apk"
ls -la <PROJECT_ROOT>/dcg_benchmark.apk
