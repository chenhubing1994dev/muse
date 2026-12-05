# IndexTTS-2 MLX 适配器的外部部署说明

Muse 核心不安装 MLX，也不自动下载模型。该 runtime 必须由用户在 **macOS + Apple Silicon** 设备独立部署。

## 固定源码与模型

- 源码：`https://github.com/solar2ain/mlx-indextts`，commit `1026564f418e633e885df349e42ccf31a0ea9884`，MIT。
- 模型：`https://huggingface.co/mlx-community/IndexTTS-2-fp16`，revision `9208353496b58eedc40f31e22296acefd80111ce`，`index-model-license`，权重非商业。
- README 的示例 clone URL `github.com/user/mlx-indextts.git` 是占位/错误地址；使用上面的真实仓库地址。
- 只把源码放入独立目录并建立隔离 Python 环境；固定 commit 后写入 `MUSE_UPSTREAM_REVISION`，模型按固定 revision 下载完成后写入 `MUSE_MODEL_REVISION`。Muse 适配器要求两个 marker 与文件实际存在。
- 将本目录 `WEIGHTS_LICENSE.md` 的绝对路径写入配置 `license_path`。不要把代码 MIT 许可当作权重的商用授权。

## CLI 参数契约

`mlx-indextts generate` 使用项目 CLI，不使用新的 HTTP 服务或第二队列。已支持参数：`--emotion`、`--emo-alpha`、`--diffusion-steps`、`--cfg-rate`、`--quantize`、`--seed`、`--max-text-tokens`。运行时 `--quantize` 只列 `4`、`8`、`fp32`，没有 `fp16` 选项。默认值是 diffusion 25、cfg 0.7、emo-alpha 0.6、max-text-tokens 120；Muse 会区分未设置与 0。

权重文件有混合精度；推文的“全精度 fp16”含义与 CLI 量化开关不能等同，精度来源记为推文声明，不设置一个并不存在的 `fp16` CLI 参数。

## Speaker 缓存

`mlx-indextts speaker -m MODEL -r reference.wav -o speaker_v20.npz` 预计算 v2 speaker conditioning。Muse 缓存旁必须有 `.npz.json` sidecar，绑定参考音频 SHA-256 与模型 revision。v1.5 与 v2 speaker 缓存不兼容。

## Muse 配置必填项

`code_dir`、`model_dir`、`python_executable`、`code_revision`、`model_revision`、`license_path`，以及每次生成的 `reference_audio`：`path`、`sha256`、`source_description`、`authorization_status=authorized`。未通过平台、依赖、revision、LICENSE、引用音频任一校验时返回 blocked/unsupported，不会转到 Piper、CantoTTS 或付费 API。

## Mac 手动验收

从 Muse 根目录执行：

```bash
bash scripts/tts_hyperfusion/verify_indextts_macos.sh CODE_DIR MODEL_DIR PYTHON_EXE
```

脚本只验证平台、marker、依赖与 CLI；**不执行真实合成**。真实合成必须在完成权限声明后另行显式触发。
