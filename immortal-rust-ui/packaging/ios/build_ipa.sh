#!/usr/bin/env bash
# Build Muse Immortal native iOS / iPadOS .ipa (arm64) with statically linked
# Fascon v1.0.0 Native Core (libmuse_fascon_core.a, ABI v10007 · 28 Pillars).
set -euo pipefail

FASCON_LIB=""
VERSION="0.2.0"
BUILD_NUM="${GITHUB_RUN_NUMBER:-1}"
OUT_IPA=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --fascon-lib) FASCON_LIB="$2"; shift 2 ;;
    --version)    VERSION="$2"; shift 2 ;;
    --build)      BUILD_NUM="$2"; shift 2 ;;
    --out)        OUT_IPA="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "${FASCON_LIB}" || ! -f "${FASCON_LIB}" ]]; then
  echo "ERROR: --fascon-lib must point to compiled libmuse_fascon_core.a (got: '${FASCON_LIB}')" >&2
  exit 1
fi
if [[ -z "${OUT_IPA}" ]]; then
  echo "ERROR: --out <path/to/output.ipa> is required" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
IOS_SDK="$(xcrun --sdk iphoneos --show-sdk-path)"
IOS_CLANG="$(xcrun --sdk iphoneos --find clang)"

# Normalize version to numeric X.Y.Z for Apple CFBundleShortVersionString
CLEAN_VER="$(echo "${VERSION}" | sed -E 's/^[^0-9]*([0-9]+(\.[0-9]+){0,2}).*/\1/')"
[[ -z "${CLEAN_VER}" ]] && CLEAN_VER="0.2.0"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/muse-ios-ipa-XXXXXX")"
trap 'rm -rf "${WORK_DIR}"' EXIT

APP_DIR="${WORK_DIR}/Payload/MuseImmortal.app"
mkdir -p "${APP_DIR}/www"

echo "=== [1/5] Compiling native iOS arm64 binary (linking Fascon Core) ==="
"${IOS_CLANG}" \
  -arch arm64 \
  -isysroot "${IOS_SDK}" \
  -miphoneos-version-min=15.0 \
  -fobjc-arc \
  -O2 -Wall -Wextra \
  -framework UIKit \
  -framework WebKit \
  -framework Foundation \
  "${SCRIPT_DIR}/main.m" \
  "-Wl,-force_load,${FASCON_LIB}" \
  -lm \
  -o "${APP_DIR}/MuseImmortal"
chmod 755 "${APP_DIR}/MuseImmortal"

echo "=== [2/5] Generating Info.plist & iPhone/iPad App Icons ==="
sed \
  -e "s/__VERSION__/${CLEAN_VER}/g" \
  -e "s/__BUILD__/${BUILD_NUM}/g" \
  "${SCRIPT_DIR}/Info.plist.in" > "${APP_DIR}/Info.plist"
plutil -lint "${APP_DIR}/Info.plist"
plutil -convert binary1 "${APP_DIR}/Info.plist"

ICON_SRC="${REPO_ROOT}/immortal-rust-ui/assets/muse-icon.png"
sips -z 120 120 "${ICON_SRC}" --out "${APP_DIR}/AppIcon60x60@2x.png" >/dev/null
sips -z 180 180 "${ICON_SRC}" --out "${APP_DIR}/AppIcon60x60@3x.png" >/dev/null
sips -z 152 152 "${ICON_SRC}" --out "${APP_DIR}/AppIcon76x76@2x~ipad.png" >/dev/null
sips -z 167 167 "${ICON_SRC}" --out "${APP_DIR}/AppIcon83.5x83.5@2x~ipad.png" >/dev/null

echo "=== [3/5] Bundling adaptive mobile UI assets ==="
cp "${REPO_ROOT}/immortal-rust-ui/packaging/mobile-pwa/index.html" "${APP_DIR}/www/index.html"
cp "${REPO_ROOT}/immortal-rust-ui/packaging/mobile-pwa/manifest.webmanifest" "${APP_DIR}/www/manifest.webmanifest"
cp "${REPO_ROOT}/immortal-rust-ui/packaging/mobile-pwa/sw.js" "${APP_DIR}/www/sw.js"

echo "=== [4/5] Verifying iOS Mach-O arm64 & Fascon ABI v10007 symbols ==="
lipo -info "${APP_DIR}/MuseImmortal" | grep -q "arm64"
otool -l "${APP_DIR}/MuseImmortal" | grep -Eq "platform (2|IOS)"
SYMS="$(nm -gU "${APP_DIR}/MuseImmortal")"
for sym in _muse_fascon_core_abi_version _muse_fascon_ivf_int8_topk_f32 _muse_fascon_ivf_train_and_partition_f32 _muse_fascon_scrim_blend_rgb_to_rgbx_u8 _muse_fascon_sha3_256 _muse_fascon_chacha20_poly1305_seal _muse_fascon_mldsa65_sign; do
  grep -Fq "${sym}" <<< "${SYMS}" || { echo "MISSING SYMBOL: ${sym}" >&2; exit 1; }
done

SIGN_ID="${IOS_SIGNING_IDENTITY:--}"
codesign --force --sign "${SIGN_ID}" --timestamp=none "${APP_DIR}"
codesign --verify --verbose=2 "${APP_DIR}"

echo "=== [5/5] Packing .ipa archive ==="
mkdir -p "$(dirname "${OUT_IPA}")"
ABS_OUT="$(cd "$(dirname "${OUT_IPA}")" && pwd)/$(basename "${OUT_IPA}")"
rm -f "${ABS_OUT}"
(cd "${WORK_DIR}" && zip -qry "${ABS_OUT}" Payload)
unzip -tq "${ABS_OUT}"
ls -lh "${ABS_OUT}"
echo "OK: iOS .ipa built and verified cleanly -> ${ABS_OUT}"
