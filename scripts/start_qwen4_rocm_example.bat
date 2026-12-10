@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Qwen4-35B-A3B AD-IQ3_S ROCm + Zen4 MoE Cache Template

REM Configurable environment variables (set before launching or edit a local copy outside Git):
if not defined LLAMA_ROCM_DIR set "LLAMA_ROCM_DIR=%~dp0..\llama.cpp-rocm"
if not defined QWEN4_GGUF_PATH set "QWEN4_GGUF_PATH=%LLAMA_ROCM_DIR%\Qwen4-35B-A3B-Uncen-GGUF\Qwen4-35B-A3B-Uncensored-AD-IQ3_S-00001-of-00002.gguf"
if not defined QWEN4_MMPROJ_PATH set "QWEN4_MMPROJ_PATH=%LLAMA_ROCM_DIR%\Qwen4-35B-A3B-Uncen-GGUF\mmproj-Qwen4-35B-A3B-f16.gguf"
if not defined MOE_CACHE_MIB set "MOE_CACHE_MIB=5500"
if not defined MOE_CACHE_CPU_SHARE set "MOE_CACHE_CPU_SHARE=0.00"
if not defined UBATCH_SIZE set "UBATCH_SIZE=256"
if not defined LLAMA_HOST set "LLAMA_HOST=127.0.0.1"
if not defined LLAMA_PORT set "LLAMA_PORT=8080"

if not exist "%LLAMA_ROCM_DIR%\llama-server.exe" (
  echo [ERROR] llama-server.exe not found under LLAMA_ROCM_DIR="%LLAMA_ROCM_DIR%".
  echo Set LLAMA_ROCM_DIR, QWEN4_GGUF_PATH, and QWEN4_MMPROJ_PATH before running.
  exit /b 1
)
if not exist "%QWEN4_GGUF_PATH%" (
  echo [ERROR] Model file not found: "%QWEN4_GGUF_PATH%"
  exit /b 1
)

set "MMPROJ_ARGS="
if exist "%QWEN4_MMPROJ_PATH%" (
  set "MMPROJ_ARGS=--mmproj "%QWEN4_MMPROJ_PATH%" --no-mmproj-offload"
)

echo ========================================================================
echo   Qwen4-35B-A3B (AD-IQ3_S) - ROCm + Zen4 AVX-512 + Dynamic MoE Cache
echo   Target:   RX 6750 GRE 12GB (ReBAR=ON, MoE Cache %MOE_CACHE_MIB% MiB, Share %MOE_CACHE_CPU_SHARE%)
echo   Endpoint: http://%LLAMA_HOST%:%LLAMA_PORT%/v1
echo ========================================================================
echo.

pushd "%LLAMA_ROCM_DIR%"
llama-server.exe ^
  -m "%QWEN4_GGUF_PATH%" ^
  %MMPROJ_ARGS% ^
  -ngl 99 ^
  --cpu-moe ^
  -ot "token_embd\.weight=CPU" ^
  --moe-cache-mib %MOE_CACHE_MIB% ^
  --moe-cache-cpu-share %MOE_CACHE_CPU_SHARE% ^
  --fit off ^
  -c 32768 ^
  -ub %UBATCH_SIZE% ^
  -np 1 ^
  -fa on ^
  -ctk q4_0 -ctv q4_0 ^
  -t 6 -tb 10 ^
  --prio 2 --poll 100 ^
  -lzm on ^
  --spec-type draft-mtp ^
  --spec-draft-n-max 1 ^
  --jinja ^
  --alias Qwen4-35B-A3B ^
  --temp 1.0 --top-p 0.95 --top-k 20 ^
  --host %LLAMA_HOST% --port %LLAMA_PORT%
popd
endlocal
