#!/usr/bin/env bash
set -euo pipefail

fixture=${1:?auth, client-a or client-b required}
out=${2:?absolute build directory required}
cd "$(dirname "$0")"
sdk="${AOSP_ROOT:?set to AOSP17 source}/prebuilts/sdk"
jdk="${JAVA_HOME:?set to AOSP JDK21}/bin"
tools="$sdk/tools/linux/bin"
android="$sdk/37.0/public/android.jar"
d8=("$jdk/java" -cp "$sdk/tools/linux/lib/d8.jar" com.android.tools.r8.D8)
apksigner=("$jdk/java" -cp "$sdk/tools/linux/lib/apksigner.jar" com.android.apksigner.ApkSignerTool)
case "$fixture" in
    auth) source_dir=auth ;;
    client-a|client-b) source_dir=client ;;
    *) exit 2 ;;
esac
input="$fixture/src/main"
work="$out/work/$fixture"
apk="$out/apk/$fixture.apk"
mkdir -p "$work" "$out/apk" "$out/keys"
tmp=$(mktemp -d "$work/build.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/classes" "$tmp/dex"

resources=()
if [[ -d "$input/res" ]]; then
    "$tools/aapt2" compile --dir "$input/res" -o "$tmp/resources.zip"
    resources=("$tmp/resources.zip")
fi
"$tools/aapt2" link -I "$android" --manifest "$input/AndroidManifest.xml" \
    -o "$tmp/unsigned.apk" "${resources[@]}"
mapfile -t sources < <(find "$source_dir/src/main/java" -name '*.java' -type f | sort)
"$jdk/javac" --release 8 -Xlint:all,-options -Werror -classpath "$android" -d "$tmp/classes" "${sources[@]}"
"$jdk/jar" --create --file "$tmp/classes.jar" -C "$tmp/classes" .
"${d8[@]}" --release --min-api 26 --lib "$android" --output "$tmp/dex" "$tmp/classes.jar"
zip -q -j "$tmp/unsigned.apk" "$tmp/dex/classes.dex"
"$tools/zipalign" -f 4 "$tmp/unsigned.apk" "$tmp/aligned.apk"

# Unique, task-local fixture identities. Retain them in the build directory for updates.
keystore="$out/keys/$fixture.p12"
if [[ ! -f "$keystore" ]]; then
    "$jdk/keytool" -genkeypair -storetype PKCS12 -keystore "$tmp/key.p12" -alias fixture \
        -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=NH Synthetic $fixture" \
        -storepass fixture-only -keypass fixture-only
    mv "$tmp/key.p12" "$keystore"
fi
"${apksigner[@]}" sign --ks "$keystore" --ks-pass pass:fixture-only --ks-key-alias fixture \
    --v4-signing-enabled false --out "$tmp/verified.apk" "$tmp/aligned.apk"
"$tools/zipalign" -c 4 "$tmp/verified.apk"
"${apksigner[@]}" verify --verbose --print-certs "$tmp/verified.apk"
"$tools/aapt2" dump badging "$tmp/verified.apk"
permissions=$("$tools/aapt2" dump permissions "$tmp/verified.apk")
printf '%s\n' "$permissions"
if [[ "$permissions" == *android.permission.INTERNET* ]]; then
    echo "Fixture requests INTERNET" >&2
    exit 1
fi
mv "$tmp/verified.apk" "$apk"
sha256sum "$apk"
