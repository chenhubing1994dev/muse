#!/usr/bin/env python3
"""Cross-platform builder for Muse's Unified Fascon v1.0.0 Native Core (`muse_fascon_core`).

Supports all 6 platforms (9 release targets) from a single pure-stdlib Python entrypoint:
  - windows-x86_64      -> muse_fascon_core.dll
  - linux-x86_64        -> libmuse_fascon_core.so (Linux & ChromeOS Intel/AMD Crostini)
  - linux-aarch64       -> libmuse_fascon_core.so (Linux & ChromeOS ARM64 Crostini)
  - macos-arm64         -> libmuse_fascon_core.dylib
  - macos-x86_64        -> libmuse_fascon_core.dylib (cross-compilable on Apple Silicon macOS)
  - ios-arm64           -> libmuse_fascon_core.a (static library for iPhone / iPad .ipa)
  - android-arm64-v8a   -> libmuse_fascon_core.so (+ JNI bridge for Android / HarmonyOS / ChromeOS ARCVM)
  - android-armeabi-v7a -> libmuse_fascon_core.so (+ JNI bridge for 32-bit Android / HarmonyOS)
  - android-x86_64      -> libmuse_fascon_core.so (+ JNI bridge for Android x86_64 / ChromeOS ARCVM)

Usage:
    python native/muse-fascon-core/build_cross_platform.py --target auto --portable
    python native/muse-fascon-core/build_cross_platform.py --target android-arm64-v8a --out-dir dist/android/arm64-v8a
"""
from __future__ import annotations

import argparse
import ctypes
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_FASCON_DIR = REPO_ROOT / "artifacts" / "fascon_eval" / "Fascon-programming-language"
EXPECTED_ABI_VERSION = 10006
ANDROID_API_LEVEL = 24

VALID_TARGETS = (
    "windows-x86_64",
    "linux-x86_64",
    "linux-aarch64",
    "macos-arm64",
    "macos-x86_64",
    "ios-arm64",
    "android-arm64-v8a",
    "android-armeabi-v7a",
    "android-x86_64",
)


def detect_host_target() -> str:
    sys_name = platform.system().lower()
    machine = platform.machine().lower()
    if sys_name == "windows":
        return "windows-x86_64"
    if sys_name == "darwin":
        return "macos-arm64" if machine in ("arm64", "aarch64") else "macos-x86_64"
    if machine in ("arm64", "aarch64"):
        return "linux-aarch64"
    return "linux-x86_64"


def lib_filename_for_target(target: str) -> str:
    if target.startswith("windows-"):
        return "muse_fascon_core.dll"
    if target.startswith("macos-"):
        return "libmuse_fascon_core.dylib"
    if target.startswith("ios-"):
        return "libmuse_fascon_core.a"
    return "libmuse_fascon_core.so"


def default_out_dir_for_target(target: str) -> Path:
    if target == detect_host_target():
        return Path(tempfile.gettempdir()) / "muse-cargo-target" / "release"
    return SCRIPT_DIR / "dist" / target


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def run_cmd(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None, label: str = "") -> str:
    tag = f"[{label}] " if label else ""
    print(f"{tag}$ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if proc.stdout:
        print(proc.stdout.rstrip(), flush=True)
    if proc.stderr:
        print(proc.stderr.rstrip(), file=sys.stderr, flush=True)
    if proc.returncode != 0:
        raise SystemExit(f"Command failed (exit {proc.returncode}): {' '.join(cmd)}")
    return proc.stdout


def resolve_fascon_toolchain(fascon_dir: Path, fascon_bin_arg: str | None) -> tuple[Path, Path, Path]:
    exe_name = "fascon.exe" if os.name == "nt" else "fascon"
    candidates: list[Path] = []
    if fascon_bin_arg:
        candidates.append(Path(fascon_bin_arg))
    env_bin = os.environ.get("MUSE_FASCON_BIN", "").strip()
    if env_bin:
        candidates.append(Path(env_bin))
    candidates.append(fascon_dir / "target" / "release" / exe_name)
    candidates.append(fascon_dir / exe_name)
    which_bin = shutil.which("fascon")
    if which_bin:
        candidates.append(Path(which_bin))

    fascon_bin: Path | None = None
    for cand in candidates:
        if cand.is_file():
            fascon_bin = cand.resolve()
            break
    if fascon_bin is None:
        raise SystemExit(
            f"Fascon compiler binary not found. Checked: {[str(c) for c in candidates]}. "
            "Pass --fascon-dir or --fascon-bin (or set MUSE_FASCON_DIR / MUSE_FASCON_BIN)."
        )

    rt_header = fascon_dir / "runtime" / "fascon2_rt.h"
    stdlib_dir = fascon_dir / "lib"
    if not rt_header.is_file() or not stdlib_dir.is_dir():
        raise SystemExit(
            f"Fascon runtime/stdlib missing under {fascon_dir}: "
            f"runtime/fascon2_rt.h={rt_header.is_file()}, lib/={stdlib_dir.is_dir()}"
        )
    return fascon_bin, rt_header.resolve(), stdlib_dir.resolve()


def resolve_windows_gcc() -> tuple[str, dict[str, str]]:
    candidates: list[Path] = []
    env_mingw = os.environ.get("MUSE_MINGW_BIN", "").strip()
    if env_mingw:
        candidates.append(Path(env_mingw) / "gcc.exe")
    scoop = os.environ.get("SCOOP", "").strip()
    if scoop:
        candidates.append(Path(scoop) / "apps" / "mingw" / "current" / "bin" / "gcc.exe")
    user_profile = os.environ.get("USERPROFILE", "").strip()
    if user_profile:
        candidates.append(Path(user_profile) / "scoop" / "apps" / "mingw" / "current" / "bin" / "gcc.exe")
    candidates.extend([
        Path(r"C:\msys64\mingw64\bin\gcc.exe"),
        Path(r"C:\mingw64\bin\gcc.exe"),
        Path(r"C:\ProgramData\chocolatey\bin\gcc.exe"),
    ])
    which_gcc = shutil.which("gcc")
    if which_gcc:
        candidates.append(Path(which_gcc))

    for cand in candidates:
        if cand.is_file():
            env = dict(os.environ)
            bin_dir = str(cand.parent)
            env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
            return str(cand), env
    raise SystemExit("MinGW-w64 gcc not found on PATH or standard Windows locations (MSYS2/Scoop/Chocolatey).")


def resolve_android_ndk(ndk_arg: str | None) -> Path:
    candidates: list[Path] = []
    if ndk_arg:
        candidates.append(Path(ndk_arg))
    for var in ("ANDROID_NDK_HOME", "ANDROID_NDK_ROOT", "ANDROID_NDK_LATEST_HOME", "ANDROID_NDK"):
        val = os.environ.get(var, "").strip()
        if val:
            candidates.append(Path(val))
    for sdk_var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        sdk = os.environ.get(sdk_var, "").strip()
        if sdk:
            ndk_parent = Path(sdk) / "ndk"
            if ndk_parent.is_dir():
                versions = sorted((p for p in ndk_parent.iterdir() if p.is_dir()), reverse=True)
                candidates.extend(versions)
            bundle = Path(sdk) / "ndk-bundle"
            if bundle.is_dir():
                candidates.append(bundle)

    for cand in candidates:
        if (cand / "toolchains" / "llvm" / "prebuilt").is_dir():
            return cand.resolve()
    raise SystemExit(
        "Android NDK not found. Set ANDROID_NDK_HOME / ANDROID_NDK_ROOT / ANDROID_HOME or pass --ndk-dir."
    )


def resolve_android_clang(ndk_dir: Path, target: str, api_level: int) -> tuple[str, dict[str, str]]:
    prebuilt = ndk_dir / "toolchains" / "llvm" / "prebuilt"
    host_dirs = [p for p in prebuilt.iterdir() if p.is_dir()]
    if not host_dirs:
        raise SystemExit(f"No LLVM prebuilt host directory found under {prebuilt}")
    bin_dir = host_dirs[0] / "bin"

    triple_map = {
        "android-arm64-v8a": f"aarch64-linux-android{api_level}-clang",
        "android-armeabi-v7a": f"armv7a-linux-androideabi{api_level}-clang",
        "android-x86_64": f"x86_64-linux-android{api_level}-clang",
    }
    base_name = triple_map[target]
    suffixes = (".cmd", ".exe", "") if os.name == "nt" else ("",)
    for suf in suffixes:
        cand = bin_dir / (base_name + suf)
        if cand.is_file():
            env = dict(os.environ)
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            return str(cand), env
    raise SystemExit(f"NDK Clang wrapper {base_name} not found in {bin_dir}")


def compiler_version_line(cc: str, env: dict[str, str]) -> str:
    try:
        proc = subprocess.run(
            [cc, "--version"],
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=10,
        )
        first = (proc.stdout or proc.stderr or "").splitlines()
        return first[0].strip() if first else cc
    except Exception:
        return cc


def smoke_test_library(lib_path: Path) -> dict[str, Any]:
    lib = ctypes.CDLL(str(lib_path))
    lib.muse_fascon_core_abi_version.argtypes = []
    lib.muse_fascon_core_abi_version.restype = ctypes.c_uint32
    abi = int(lib.muse_fascon_core_abi_version())
    if abi < EXPECTED_ABI_VERSION:
        raise SystemExit(f"Smoke test failed: ABI {abi} < expected {EXPECTED_ABI_VERSION}")

    lib.muse_fascon_sha3_256.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_uint8)]
    lib.muse_fascon_sha3_256.restype = ctypes.c_int32
    probe = b"muse-fascon-cross-platform-smoke"
    out = (ctypes.c_uint8 * 32)()
    rc = int(lib.muse_fascon_sha3_256(probe, len(probe), out))
    if rc != 0:
        raise SystemExit(f"Smoke test failed: muse_fascon_sha3_256 returned {rc}")
    got_hex = bytes(out).hex()
    want_hex = hashlib.sha3_256(probe).hexdigest()
    if got_hex != want_hex:
        raise SystemExit(f"Smoke test SHA3-256 mismatch: got={got_hex} want={want_hex}")

    return {"abi_version": abi, "sha3_256_parity": True, "smoke_ok": True}


def build_target(
    *,
    target: str,
    fascon_dir: Path,
    fascon_bin_arg: str | None,
    out_dir: Path,
    portable: bool,
    ndk_dir_arg: str | None,
    android_api: int,
    skip_smoke: bool,
) -> dict[str, Any]:
    fascon_bin, rt_header, stdlib_dir = resolve_fascon_toolchain(fascon_dir, fascon_bin_arg)
    is_android = target.startswith("android-")
    host_target = detect_host_target()

    stage = Path(tempfile.mkdtemp(prefix="muse-fascon-core-build-"))
    try:
        # 1. Stage compiler, stdlib, runtime header, and Muse Fascon/C sources cleanly
        staged_fascon = stage / fascon_bin.name
        shutil.copy2(fascon_bin, staged_fascon)
        if os.name != "nt":
            staged_fascon.chmod(0o755)
        shutil.copy2(rt_header, stage / "fascon2_rt.h")
        shutil.copytree(stdlib_dir, stage / "lib")

        sources = [
            "muse_compute_core.fsc",
            "muse_pqc_crypto.fsc",
            "muse_core_plat.c",
            "muse_core_compute_shim.c",
            "muse_core_crypto_shim.c",
        ]
        if is_android:
            sources.append("muse_core_android_jni.c")
        for fname in sources:
            src = SCRIPT_DIR / fname
            if not src.is_file():
                raise SystemExit(f"Missing required source file: {src}")
            shutil.copy2(src, stage / fname)

        # 2. Transpile Fascon modules -> C11 via Fascon v1.0.0 compiler
        fascon_arch_flags = ["--ptr-bits", "32"] if target == "android-armeabi-v7a" else []
        print(f"=== [1/4] fascon check + regions + build (muse_compute_core.fsc) [{target}] ===", flush=True)
        run_cmd([str(staged_fascon), "check", *fascon_arch_flags, "muse_compute_core.fsc"], cwd=stage, label="fascon")
        run_cmd([str(staged_fascon), "regions", *fascon_arch_flags, "muse_compute_core.fsc"], cwd=stage, label="fascon")
        run_cmd([str(staged_fascon), "build", *fascon_arch_flags, "muse_compute_core.fsc"], cwd=stage, label="fascon")

        print(f"=== [2/4] fascon check + build (muse_pqc_crypto.fsc) [{target}] ===", flush=True)
        run_cmd([str(staged_fascon), "check", *fascon_arch_flags, "muse_pqc_crypto.fsc"], cwd=stage, label="fascon")
        run_cmd([str(staged_fascon), "build", *fascon_arch_flags, "muse_pqc_crypto.fsc"], cwd=stage, label="fascon")

        shutil.copy2(stage / "build" / "muse_compute_core.fascon.c", stage / "muse_compute_core.fascon.c")
        crypto_c = (stage / "build" / "muse_pqc_crypto.fascon.c").read_text(encoding="utf-8")
        crypto_decl = re.sub(
            r"(?m)^#define FASCON2_RT_IMPLEMENTATION\r?$",
            "/* FASCON2_RT_IMPLEMENTATION provided by compute unit */",
            crypto_c,
        )
        (stage / "muse_pqc_crypto.decl.c").write_text(crypto_decl, encoding="utf-8")

        # 3. Select target C11 compiler & flags
        compile_env = dict(os.environ)
        c_flags = ["-O3", "-std=c11", "-I."]
        link_flags: list[str] = []
        link_libs: list[str] = []
        c_units = ["muse_core_plat.c", "muse_core_compute_shim.c", "muse_core_crypto_shim.c"]

        is_static_archive = False
        libtool_bin = "libtool"
        if target == "windows-x86_64":
            cc, compile_env = resolve_windows_gcc()
            if not portable and host_target == "windows-x86_64":
                c_flags.append("-march=native")
            link_flags = ["-O3", "-shared", "-static-libgcc"]
            link_libs = ["-ladvapi32", "-lm"]
        elif target in ("linux-x86_64", "linux-aarch64"):
            if target == "linux-aarch64" and host_target != "linux-aarch64":
                cc = (
                    os.environ.get("CC")
                    or shutil.which("aarch64-linux-gnu-gcc")
                    or shutil.which("clang")
                    or "aarch64-linux-gnu-gcc"
                )
            else:
                cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("clang") or "cc"
            c_flags.append("-fPIC")
            if not portable and host_target == target:
                c_flags.append("-mcpu=native" if target == "linux-aarch64" else "-march=native")
            link_flags = ["-O3", "-shared", "-Wl,-soname,libmuse_fascon_core.so"]
            link_libs = ["-lm", "-lpthread"]
        elif target in ("macos-arm64", "macos-x86_64"):
            cc = os.environ.get("CC") or shutil.which("clang") or "clang"
            arch = "arm64" if target == "macos-arm64" else "x86_64"
            c_flags.extend(["-arch", arch, "-mmacosx-version-min=11.0", "-fPIC"])
            if not portable and host_target == target:
                c_flags.append("-mcpu=native" if arch == "arm64" else "-march=native")
            link_flags = [
                "-O3",
                "-arch",
                arch,
                "-mmacosx-version-min=11.0",
                "-dynamiclib",
                "-install_name",
                "@rpath/libmuse_fascon_core.dylib",
            ]
            link_libs = ["-lm"]
        elif target == "ios-arm64":
            ios_sdk = run_cmd(
                ["xcrun", "--sdk", "iphoneos", "--show-sdk-path"],
                cwd=stage,
                label="xcrun",
            ).strip()
            cc = run_cmd(
                ["xcrun", "--sdk", "iphoneos", "--find", "clang"],
                cwd=stage,
                label="xcrun",
            ).strip()
            libtool_bin = run_cmd(
                ["xcrun", "--sdk", "iphoneos", "--find", "libtool"],
                cwd=stage,
                label="xcrun",
            ).strip()
            c_flags.extend(["-arch", "arm64", "-isysroot", ios_sdk, "-miphoneos-version-min=15.0", "-fPIC"])
            is_static_archive = True
        elif is_android:
            ndk_dir = resolve_android_ndk(ndk_dir_arg)
            cc, compile_env = resolve_android_clang(ndk_dir, target, android_api)
            c_flags.extend(["-fPIC"])
            if target == "android-armeabi-v7a":
                c_flags.append("-Wno-atomic-alignment")
            c_units.append("muse_core_android_jni.c")
            link_flags = ["-O3", "-shared", "-Wl,-soname,libmuse_fascon_core.so"]
            if target in ("android-arm64-v8a", "android-x86_64"):
                # Android 15+ 16KB memory page-size compatibility
                link_flags.append("-Wl,-z,max-page-size=16384")
            link_libs = ["-lm"]
        else:
            raise SystemExit(f"Unsupported target: {target}")

        # 4. Compile & link unified shared library
        cc_ver = compiler_version_line(cc, compile_env)
        print(f"=== [3/4] Compiling C11 units with {cc_ver} ===", flush=True)
        objs: list[str] = []
        for unit in c_units:
            obj = unit.replace(".c", ".o")
            run_cmd([cc, *c_flags, "-c", unit, "-o", obj], cwd=stage, env=compile_env, label="cc")
            objs.append(obj)

        out_dir.mkdir(parents=True, exist_ok=True)
        lib_name = lib_filename_for_target(target)
        out_path = (out_dir / lib_name).resolve()

        if is_static_archive:
            print(f"=== [4/4] Archiving static {out_path} ===", flush=True)
            run_cmd([libtool_bin, "-static", "-o", str(out_path), *objs], cwd=stage, env=compile_env, label="libtool")
        else:
            print(f"=== [4/4] Linking standalone {out_path} ===", flush=True)
            run_cmd([cc, *link_flags, "-o", str(out_path), *objs, *link_libs], cwd=stage, env=compile_env, label="ld")

        size_bytes = out_path.stat().st_size
        digest = sha256_file(out_path)
        (out_dir / f"{lib_name}.sha256").write_text(f"{digest}  {lib_name}\n", encoding="utf-8")

        smoke: dict[str, Any] = {"skipped": True, "reason": "cross-compiled target"}
        if not skip_smoke and target == host_target:
            smoke = smoke_test_library(out_path)
            print(f"=== [SMOKE PASS] ABI v{smoke['abi_version']} | SHA3-256 parity OK ===", flush=True)

        meta = {
            "target": target,
            "library": lib_name,
            "path": str(out_path),
            "bytes": size_bytes,
            "sha256": digest,
            "abi_version": EXPECTED_ABI_VERSION,
            "portable": portable,
            "compiler": cc_ver,
            "android_jni": is_android,
            "built_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "smoke": smoke,
        }
        (out_dir / "build_metadata.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"BUILT: {out_path} ({size_bytes} bytes, sha256={digest[:16]}...)", flush=True)
        return meta
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Build Muse Unified Fascon v1.0.0 Native Core across 6 platforms (9 targets).")
    parser.add_argument(
        "--target",
        default="auto",
        choices=("auto", *VALID_TARGETS),
        help="Target platform/ABI (default: auto-detect host)",
    )
    parser.add_argument(
        "--fascon-dir",
        default=os.environ.get("MUSE_FASCON_DIR", str(DEFAULT_FASCON_DIR)),
        help="Path to Fascon-programming-language checkout",
    )
    parser.add_argument("--fascon-bin", default=None, help="Explicit path to compiled fascon(.exe) binary")
    parser.add_argument("--out-dir", default=None, help="Output directory for built shared library")
    parser.add_argument("--portable", action="store_true", help="Portable CPU codegen (default on; omits -march=native)")
    parser.add_argument("--native-arch", action="store_true", help="Opt-in host -march=native tuning (non-portable)")
    parser.add_argument("--ndk-dir", default=None, help="Path to Android NDK (required for android-* targets)")
    parser.add_argument("--android-api", type=int, default=ANDROID_API_LEVEL, help="Android minSdk API level (default: 24)")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip ctypes load & SHA3-256 smoke test")
    args = parser.parse_args(argv)

    target = detect_host_target() if args.target == "auto" else args.target
    out_dir = Path(args.out_dir) if args.out_dir else default_out_dir_for_target(target)
    portable = not args.native_arch

    build_target(
        target=target,
        fascon_dir=Path(args.fascon_dir),
        fascon_bin_arg=args.fascon_bin,
        out_dir=out_dir,
        portable=portable,
        ndk_dir_arg=args.ndk_dir,
        android_api=args.android_api,
        skip_smoke=args.skip_smoke,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
