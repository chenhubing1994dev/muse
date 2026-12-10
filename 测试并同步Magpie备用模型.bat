@echo off
cd /d "%~dp0"
chcp 65001 >nul
title Muse - 测试并同步 Magpie 备用模型
echo ========================================================================
echo   Muse 流程脚本：探测 Magpie (127.0.0.1:3425) 可用模型并同步为备用模型
echo ========================================================================
echo.
py -3.11 scripts\probe_magpie_models.py --sync-opencode
echo.
pause