#!/bin/bash
# build.sh <hap-sign-tool.jar> <android.jar> <d8> <out.dex.jar>: OH's hap-sign-tool as Westlake's on-device installer
# loads it (OhAppInstaller: a class loader in the Play Store's process), from the SDK's own jar:
# - the Java 9+ multi-release copies and module-info dropped (Android's d8 takes the base classes; d8 8.6+ needed:
#   34.0.0's failed on BouncyCastle's CRMF and CMS classes);
# - LogUtils' pattern "\{}" written "\{\}" (the same pattern to Java; Android's ICU regex refused the bare '}' and
#   the class failed to initialize);
# - CertChainUtils replaced (src/): the tool's own check of the profile chain it has just signed with is skipped,
#   since BouncyCastle's PKIX builder, the only one on Android, cannot build the sample chain (the same on a PC JVM
#   with BouncyCastle first). OH's bundle manager verifies the signature when it installs the bundle.
# The jar's resources (log4j and help files, service registrations) stay beside classes.dex.
set -euo pipefail
JAR=$1 ANDROID=$2 D8=$3 OUT=$4
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -p "$W/x" "$W/dex" "$W/cls"
(cd "$W/x" && unzip -q "$JAR" && rm -rf META-INF/versions && find . -name module-info.class -delete)
python3 -I - "$W/x/com/ohos/hapsigntool/utils/LogUtils.class" <<'PY'
import sys
p = sys.argv[1]; d = open(p, 'rb').read()
bad, good = b'\x01\x00\x03\\{}', b'\x01\x00\x04\\{\\}'
assert d.count(bad) == 1, 'LogUtils pattern not found'
open(p, 'wb').write(d.replace(bad, good))
PY
javac -nowarn --release 8 -cp "$JAR" -d "$W/cls" "$(dirname "$0")/src/com/ohos/hapsigntool/utils/CertChainUtils.java"
cp "$W/cls/com/ohos/hapsigntool/utils/CertChainUtils.class" "$W/x/com/ohos/hapsigntool/utils/"
(cd "$W/x" && zip -q -r "$W/full.jar" .)
"$D8" --release --min-api 34 --lib "$ANDROID" --output "$W/dex" "$W/full.jar"
rm -f "$OUT"; (cd "$W/dex" && zip -q "$OUT" classes.dex)
(cd "$W/x" && find . -type f ! -name '*.class' | grep -vE '^\./META-INF/(MANIFEST.MF|.*\.(SF|RSA|DSA))$' | sed 's#^\./##' | zip -q "$OUT" -@)
echo "HAP_SIGN_DEX $OUT $(sha256sum "$OUT" | cut -c1-16)"
