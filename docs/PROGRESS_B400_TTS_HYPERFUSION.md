# PROGRESS_B400 — TTS / 视频链路超融合

日期：2026-11-29  
分支：b391-full-fusion（当前不是 main；不切换分支以保护未提交工作）  
批次：B400

## 已实现

1. 共享层：平台/依赖/许可证/授权/参考音频来源探测与 fail-closed；参数校验；afftdn 命令构造；manifest 与 SHA256。
2. IndexTTS-2：固定 MLX CLI 适配器、情绪混合、每段参数、参考声音来源、超时/取消/输出大小限制、Mac 手动验证脚本。
3. SoulX-Podcast：固定同步 HF CLI 适配器、Linux + CUDA 门禁、方言 checkpoint、粤语前缀、多说话人格式、副语言标签白名单、逐 speaker 来源记录、Linux 手动验证脚本。
4. VideoTaskWorker：批准 brief 中的 narration.engine 与 engine_config 被传入现有 VideoProductBuilder；SoulX 对话脚本展开为字幕/旁白文本；未知 engine 不 fallback；外部 TTS 配置进入 Commander 生成输入 fingerprint。
5. VideoProductBuilder：多镜头与单镜头都走现有旁白路径；模型 variant 进入 runtime identity；合成后检查 hash-bound WAV，ffprobe 对齐镜头时长，再进入现有 QA/product manifest。
6. Publish gate：Index 非商业权重无书面授权记录时拒绝发布；SoulX 保留 Apache-2.0 LICENSE。
7. 固定上游代码 commit / 模型 revision 与 Hugging Face 文件清单、大小、LFS SHA256 已记录到 reports/patches/B400_*_FILES.json。
8. 文档与回归记录：本文件、B400 侦察报告、能力映射表、模型文件清单和补丁索引。
9. 产品库：status_api 从 storyboard.narration.synthesis 安全投影 engine/model revision/license/non_commercial/audio SHA；UI 展示旁白引擎与许可，绝不返回参考声音路径。

## 真实验证
- Python unittest 全量：3132 passed，0 failures，0 errors，1 skipped（Windows Python 3.11；该轮全量回归在最后一次 SoulX helper output_path 签名修复前执行）。
- Muse full-depth diagnostics：28/28 stages，168/168 checks，RESULT: ALL PASSED。此诊断在修复 SoulX helper 缺失 output_path 参数后再次运行，D1.1 static undefined-global scan 通过。
- TTS/视频专项：150 tests passed（在 SoulX helper output_path 修复后再次执行；Index/SoulX shared layer、publish gate、adapter routing、VideoProductBuilder、VideoTaskWorker）。
- Worker 新路由测试：IndexTTS、SoulX、多说话人 flatten、unknown engine fail-closed 均通过。
- Rust/Tauri：15/15 tests、Clippy -D warnings、release build 通过；构建产物已备份后替换。详细记录见 reports/patches/b400_rust_temp_copy_validation.log。
- ffmpeg：本机 8.1.1 afftdn 默认值已完整读取并记录于 reports/patches/B400_AFFTDN_DEFAULTS.md；未做主观听感校准。
- 产品库元数据：StatusApiTests.test_video_product_listing_exposes_verified_quality_warnings_and_timestamps 通过；检查确认参考音频本地路径不会泄漏。
- 前端：svelte-check 0 errors / 0 warnings；Vite production build 178 modules、1.93s。

## 明确未执行 / 限制
- IndexTTS-2 MLX：当前 Windows + AMD 不支持；真实合成未执行。需在 Apple Silicon macOS 按 scripts/tts_hyperfusion/verify_indextts_macos.sh 手动验证。
- SoulX-Podcast：固定代码/依赖要求 Linux + CUDA；当前 Windows + AMD 不支持；真实合成未执行。需在 Linux NVIDIA CUDA 按 scripts/tts_hyperfusion/verify_soulx_linux.sh 手动验证。
- 推文作者的硬件/系统 unknown；“声音：SoulX”的使用角色 unknown；“双长段微情绪”含义 unknown；fp16 CLI 参数不存在；afftdn 参数未校准。
- 由于当前分支不是 main 且工作树含先前混合改动，本批次不做 Git commit，不切分支、不 stash、不 reset。所有变更保留在当前工作树，补丁索引记录文件路径。
## 后续验收命令

Windows（只验证不支持平台 fail-closed 与单测，不触发真实合成）：
- py -3.11 -m unittest tests.test_tts_hyperfusion tests.test_tts_hyperfusion_publish_gate tests.test_video_tts_adapter_routing tests.test_video_product_builder tests.test_video_task_worker -v
- py -3.11 scripts/muse_full_diag.py --merge-smoke reports/qw_smoke/smoke_part.json --merge-smoke-log reports/qw_smoke/smoke_part.log

Apple Silicon macOS：
- bash scripts/tts_hyperfusion/verify_indextts_macos.sh

Linux NVIDIA CUDA：
- bash scripts/tts_hyperfusion/verify_soulx_linux.sh

所有真实合成必须在目标平台完成并产出真实 WAV、SHA256、manifest、ffprobe 与 QA 证据后，才能把对应引擎状态提升为“已验证”。