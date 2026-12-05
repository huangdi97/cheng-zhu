# 本地语音识别改为「设置里按需安装」

状态：已实现（生产候选分支 `feat/chengzhu-v2-production-candidate-convergence`）
影响范围：`backend/services/stt/asr_pack.py`、`backend/services/stt/asr_pack_manifest.py`、
`backend/services/stt/engines.py`、`backend/main.py`、`backend/api/common/router.py`、
`frontend/src/components/settings/LocalAsrPackCard.tsx`

## 背景

v2 的 Windows 安装包为了体积把本地语音识别（faster-whisper + ctranslate2 + onnxruntime(VAD) +
PyAV + tokenizers/hf_xet）整块排除，sidecar 297.8 → 99.9 MB，安装包 198.8 → 138.9 MB。
代价是：选了「本地 whisper」的用户会拿到一句「组件未随本安装包提供」，然后没有出路
（除非自己会 `build_sidecar.py --with-local-asr`）。

真实需求是：安装包保持精简，但用户能在**设置里一键把本地 ASR 装到合适的位置**。

## 决策

一键下载的**不是**我们托管的某个 zip，而是 **PyPI 上固定版本的官方 wheel 清单**：

- `backend/services/stt/asr_pack_manifest.py` 里写死 17 个 wheel 的 `(发行名, 版本, 文件名, URL,
  SHA256, 字节数)`（78,032,643 字节），版本与本机验证用的 `build/sidecar-venv` 完全一致（cp313 / win_amd64）；
- 冻结运行时**已经自带**的发行包（numpy / packaging / PyYAML / anyio / click / idna /
  typing-extensions / h11）不再放进 pack：后端启动时就把它们导入进 `sys.modules`，pack 里那份
  只会被下载、校验、解包，然后永远不被 import（numpy 一个就 12.6 MB）。剔除前用
  `pyi-archive_viewer -r -b <exe>` 对着真实产物核过，清单里的 `EXCLUDED_AS_ALREADY_BUNDLED`
  与生成脚本的 `ALREADY_IN_THE_FROZEN_RUNTIME` 是同源记录；`verify_runtime()` 在装完后真实
  import 五个原生模块，等于同时把「侧车是否仍提供这些包」验掉；
- 清单由 `scripts/gen_asr_pack_manifest.py` 从 pip 自己的解析报告 + PyPI 元数据生成，
  不是手写，也不在运行时猜测；
- 安装时逐个下载 → 校验大小 + SHA256 → 解包到 `<用户数据>/cache/asr-pack/v1/site-packages` →
  把它插到 `sys.path[0]` 并 `os.add_dll_directory` 收进每个含 DLL/.pyd 的目录；
- Whisper 权重同时预取到 `<...>/asr-pack/v1/models`（`download_root` 指向这里），
  带字节进度，避免首次识别卡在 150 MB 的静默下载上。

## 为什么不是另外两种更「顺手」的方案

1. **发布一个 90 MB 的 release 资产，安装包内置 URL**
   需要往已发布版本上增加资产（会改动已发布的 beta 包），属于对外发布动作，本轮没有授权；
   而且单一托管点挂掉就没有退路。走 PyPI 则复用公共基础设施 + 每文件哈希，无需我们发布任何东西。

2. **把 pack 做成第二个 PyInstaller 产物（独立 ASR sidecar 进程）**
   要维护第二份 spec、第二个进程的生命周期与 IPC，还要为它准备分发渠道；
   而 Python 侧的替代方案只需把 wheel 解包进用户目录，同一份代码在开发环境与冻结环境都能跑。
   代价是依赖 CPython ABI 与本机一致（见「已知限制」）。

## 不可妥协的几条规则（都有测试）

- **没有清单就没有安装**：URL/哈希来自代码内清单，不接受运行时传入的任意地址；
- **大小与 SHA256 都校验**，任何一个不符即拒绝，且不留半成品（staging 目录 + 原子换入）；
- **旧包在新包装好之前一直可用**：替换的是 `site-packages` 目录，失败时原目录原封不动；
- **断线重试**：每个 wheel 最多 3 次，退避 2s/4s（本机实测会碰到 `SSL: UNEXPECTED_EOF_WHILE_READING`，
  没有重试就等于「一键安装看运气」）；
- **zip 路径逃逸拒绝**（`../` 与绝对路径），wheel 的 `.data/purelib|platlib` 归位到 site-packages 根；
- **卸载只在没人占用时成功**，否则明确提示「退出成竹后重试」，不静默半删。
- **装完就真 import 一遍**（`verify_runtime()`）：numpy/ctranslate2/onnxruntime/av/faster_whisper
  任一失败即报错，不把「下载完成」当成「可用」。

## 验证

见 `reports/CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §8.6：

- 单元测试 `backend/tests/test_asr_pack.py`（19 项，本地 HTTP 服务器喂假 wheel，不联网）；
- 真实端到端：从 PyPI 下载 78.0 MB / 17 个 wheel，安装后 `faster_whisper.__file__` 落在 pack 目录内，
  用 pack 里的 ctranslate2 真实解码一段音频；
- 前端 `LocalAsrPackCard.test.tsx`（6 项）+ `tsc -b` 通过。

## 已知限制（写在这里，避免下次重新讨论）

- **需要 Python 3.13 / win_amd64**：清单是按冻结运行时（CPython 3.13.16）钉死的。
  换 Python 小版本要重新生成清单（`scripts/gen_asr_pack_manifest.py`），否则 wheel 标签对不上。
- **需要能访问 `files.pythonhosted.org` 与 `huggingface.co`**：后者在中国大陆常常不可达，
  此时组件能装好但模型预取失败，会明确报错；`hf_hub` 支持 `HF_ENDPOINT` 镜像，可在此场景下设置。
- **卸载后不会自动降级配置**：用户配置的 `stt_provider=whisper` 仍在，下次加载模型会报「尚未安装」。
- **进程内已加载运行时则拒绝卸载/替换**（Windows 文件占用）。实测：冻结产物里装完包再在**同一进程**
  调卸载会返回 409 并提示退出后重试，且此时一个字节都不删（早期版本会先 rmtree 再校验，导致「半删」，已修）。
