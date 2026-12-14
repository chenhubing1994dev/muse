# Muse 灵境 · 鸿蒙 (HarmonyOS) / 安卓 (Android) / ChromeOS 使用指南

本目录提供两套互补方案，均支持竖屏手机、折叠屏、平板与桌面分屏的自适应布局：

## 方案一：离线自适应 PWA（推荐，零依赖秒开）
适用于 **HarmonyOS（含鸿蒙 NEXT 浏览器）**、**Android** 与 **ChromeOS**：
1. 解压 `Muse-Immortal-*-Android-HarmonyOS-ChromeOS-PWA.zip`。
2. 直接使用浏览器打开 `index.html`，或在局域网/本地起一个静态服务（如 `python3 -m http.server 8080`）。
3. 在华为浏览器 / Chrome 菜单中点击 **「添加到桌面 / 安装应用」**，即可获得全屏独立图标与离线缓存体验。

## 方案二：ARM64 原生桌面二进制（进阶）
适用于 **ChromeOS Linux (Crostini)**、**Android Termux + X11**、以及 **HarmonyOS Linux 容器 / 桌面模式**：
1. 下载 `Muse-Immortal-*-Linux-ARM64-ChromeOS-Termux-Harmony.tar.gz`。
2. 解压后运行 `./muse-immortal`；窗口窄于 `860px` 时将自动切换为底部触控导航栏与单列自适应视图。
