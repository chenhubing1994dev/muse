项目：<MUSE_ROOT>（Tauri 外壳 + muse-engine Python sidecar + ui-prototype 前端）
总目标：真实修改代码、真实运行测试，修复所有问题，打通所有流程，补全项目文档中已规划的功能，用日志证明。

硬性约束：
1. 严禁调用、委派或启动任何 Coding agents，也严禁使用子代理、Task 工具、"派专家任务"，包括 Kiro CLI、Claude Code、Codex、Cursor、Copilot、Q Developer，及通过扩展、MCP、终端间接启动它们。所有分析、编码、测试由我自己完成。确实只能靠它们完成的步骤，停下来告知用户。
2. 有命令执行能力时自己运行、读日志、修复、重跑，不让用户代跑。
3. 工作树有用户未提交的混合改动：禁止 git stash / commit / reset / checkout / clean / rebase。
4. 只结束自己启动的进程，记录 PID，用完关闭并确认端口释放。不动 8080 端口上的 PID 37744 等非自己启动的进程。
5. 不删除文件。不读取、不打印、不外传 .env、API Key、token，检查密钥只报告"已设置/未设置"。
6. 预授权：可向 .venv_dev 或项目 venv 安装 pytest 及 requirements*.txt 已列出的包。其他依赖、npm install、联网下载，先列清单问用户。
7. 只在 <MUSE_ROOT> 内改动。
8. 区分三种状态：已运行验证通过 / 仅静态确认 / 未验证。禁止把诊断说成修复，把"可启动"说成"已打通"。没有日志证据的"通过"不算。
9. 凭空想出的新功能只列入 FEATURES.md 的"待用户确认"，不擅自实现。

已确认的环境事实：
- 可用 Python：D:/CDisk/AppData_Local_Programs_Python/Python311/python.exe，运行需 PYTHONPATH=src。
- 项目 .venv 的 pyvenv.cfg 路径指向 D:\CDisk，与实际位置不符，且没有 pytest。
- Vite dev server 在 Windows 报 esbuild Access Denied，ui-prototype/dist 已构建。
- muse.* 模块可 import，Dashboard 与 status_api 可启动。
- IndexTTS-2（需 Apple Silicon）、SoulX-Podcast（需 Linux+CUDA）在本机 fail-closed，属预期，不要伪造实现。
- Git Bash 下 Windows 原生命令的单斜杠参数会被路径转换吃掉，使用 // 转义。

完成的定义（须同时满足）：
(1) pytest 全部通过，或每个跳过项有明确的平台/外部资源理由；
(2) scripts\muse_e2e.py 全部通过；
(3) ISSUES.md 无未修复的致命或重要问题；
(4) 从零启动脚本能跑通。

每阶段结束汇报：改了哪些文件；测试数字（通过/失败/跳过）；剩余问题；需要用户做的事（没有写"无"）。

## 环境根因补充记录(2026-11-30)
- `<MUSE_ROOT>` 整个目录带 `Mandatory Label\Low Mandatory Level` 标签(icacls 可见,老文件也有,非本轮新增)。
- 后果:该目录内任何 venv 自带的 python.exe 启动时读不到同目录 pyvenv.cfg,退出码 107。项目既有 `.venv` 和新建 `.venv_dev` 都复现此症状。
- 这很可能就是 vite.config.js 注释里提到的 esbuild Access Denied 的同一根因。
- **可行绕过方案(已验证)**:venv 建在项目目录之外(本轮用 `D:\venvs\muse_dev`),运行时设 `PYTHONPATH=<MUSE_ROOT>\src` 指回项目代码,python.exe 可正常执行。
- 以后任何需要新建 Python 虚拟环境的场合,都建在 `D:\venvs\` 下,不要建在项目目录内。

## 规则补充(2026-11-30 20:24 用户追加)
1. 例外授权:允许使用项目外的 D:\venvs\muse_dev 作为测试环境,并在其中 pip install。除此之外仍只在 <MUSE_ROOT> 内改动。项目外创建的所有文件/目录(含 /tmp 的对照 venv)须列入 PROGRESS.md。
2. 删除:不得删除文件。唯一例外是本次会话自己创建的临时文件,且必须记入 CHANGELOG.md。
3. 可选依赖:按需安装。cryptography/numpy/Pillow 等有现成 wheel 的轻量包,测试因缺它们失败时可直接装;需要编译或下载大文件的(llama-cpp-python、playwright 浏览器、faster-whisper/piper-tts 模型、opencv、scrapling)先列清单问用户。
4. 禁止修改任何 ACL 或完整性标签(不执行 icacls 写操作、不使用 /setintegritylevel)。只允许只读查看。
