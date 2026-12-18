#!/usr/bin/env bash
# Build the FUTO v4 bridge against a pinned external FUTO Keyboard checkout.
#
# FUTO source is not vendored in this repository. The checkout is supplied by
# the operator and must be at the pinned upstream revision.
set -euo pipefail

PINNED_FUTO_COMMIT="0e47cdaf7932c4899d0860d24c619167b791e92a"

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "usage: $0 <futo-source-checkout> [output-directory]" >&2
    exit 2
fi

FUTO_SRC="$(cd "$1" && pwd)"
OUT_DIR="${2:-$(cd "$(dirname "$0")" && pwd)/build}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

actual_commit="$(git -C "$FUTO_SRC" rev-parse HEAD)"
if [[ "$actual_commit" != "$PINNED_FUTO_COMMIT" ]]; then
    echo "FUTO checkout is not at the pinned revision." >&2
    echo "expected: $PINNED_FUTO_COMMIT" >&2
    echo "actual:   $actual_commit" >&2
    exit 3
fi

CORE_BUILD="$OUT_DIR/futo-core"
cmake -S "$FUTO_SRC/native/jni" -B "$CORE_BUILD" \
    -DEXT_BUILD=ON -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$CORE_BUILD" --target jni_latinime_common_static \
    --parallel "${AKM_BUILD_JOBS:-8}"

if [[ -n "${JAVA_HOME:-}" ]]; then
    JNI_INC="$JAVA_HOME/include"
elif [[ "$(uname -s)" == "Darwin" ]] && command -v /usr/libexec/java_home >/dev/null 2>&1; then
    JNI_INC="$(/usr/libexec/java_home)/include"
else
    echo "JAVA_HOME must point at a JDK with JNI headers." >&2
    exit 4
fi
if [[ ! -f "$JNI_INC/jni.h" ]]; then
    echo "jni.h not found under $JNI_INC" >&2
    exit 4
fi

PLATFORM_INC=""
case "$(uname -s)" in
    Darwin) PLATFORM_INC="$JNI_INC/darwin" ;;
    Linux) PLATFORM_INC="$JNI_INC/linux" ;;
esac

CXX="${CXX:-c++}"
"$CXX" -std=c++17 -O2 -DHOST_TOOL -pthread \
    -I"$FUTO_SRC/native/jni" \
    -I"$FUTO_SRC/native/jni/src" \
    -I"$JNI_INC" \
    ${PLATFORM_INC:+-I"$PLATFORM_INC"} \
    "$(cd "$(dirname "$0")" && pwd)/futo_v4_bridge.cpp" \
    "$CORE_BUILD/libjni_latinime_common_static.a" \
    -o "$OUT_DIR/futo_v4_bridge"

echo "built: $OUT_DIR/futo_v4_bridge"
