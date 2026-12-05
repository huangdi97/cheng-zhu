# Chengzhu V2 — Runtime Acceptance（本轮实际执行记录）

环境：Windows / Python 3.13.16 (`E:\AI\面试助手\.venv`) / Node 22 / ruff 0.16.9
工作树：`E:\AI\面试助手\.runtime\pc-wt`
Base SHA：`1700342684666ff189c7066b5575ca9bdf208384`
源码 SHA（含本轮改动）：见 `CHENGZHU_V2_FINAL_REALITY_REPORT.md` §A（提交后填写）

本文件只写**我实际跑过的命令与真实输出**。没有跑的一律在 §7 列出，并写明原因。

---

## 1. Backend

### 1.1 Lint

```powershell
cd backend; ruff check .
```

```
ruff 0.16.9
All checks passed!
```

### 1.2 语法检查（CI 同款 + 本轮改动文件）

```powershell
python -m py_compile main.py api/assist/pipeline.py api/common/router.py \
  services/privacy/at_rest.py services/privacy/exposure.py
```

→ `PYCOMPILE_EXIT=0`

### 1.3 全量测试

```powershell
cd backend; python -m pytest -q --tb=short
```

```
3 failed, 1523 passed, 4 skipped, 1 warning in 394.56s (0:06:34)
```

失败明细（`--tb=short`）：

```
tests/test_v2_runtime_provenance.py::test_runtime_fingerprint_ignores_only_release_version_and_non_runtime_files
tests/test_v2_runtime_provenance.py::test_runtime_fingerprint_changes_when_algorithm_or_dependency_changes
tests/test_v2_stable_python_environment_replay.py::test_sidecar_python_patch_pin_is_a_runtime_fingerprint_input

RuntimeError: runtime fingerprint input set is empty   (scripts/runtime_fingerprint.py:178)
```

分类：**ENVIRONMENT_BLOCKER**（非 PRODUCT_DEFECT，非 TEST_DEFECT）。根因与取证：

1. `runtime_fingerprint._tracked_files()` 先用 `git -C <repo> ls-files`，失败才回落 `rglob`。
2. 本会话中 Python 子进程拿不到 `TMP/TEMP`，`tempfile.mkdtemp()` 回落到 CWD，
   于是测试的「临时仓库」被创建在**仓库目录内**：

```
tmp: E:\AI\面试助手\tmp2i2vg8rq
git -C <tmp> ls-files → rc 0, stdout ''
```

   即 `git ls-files` **成功但返回空**（因为它向上找到了外层仓库，输出相对于该子目录为空），
   于是既不触发回落分支，也没有任何输入文件 → 输入集为空。

3. 对照：同一 SHA 的 Linux CI run `40091037886` 中 `backend` job 为 **success**
   （`TMPDIR=/tmp`，临时目录不在仓库内）。

未采取的动作：没有为了「变绿」而改测试、改断言或删除用例。
`[本机]` 结论：1523/1529 通过，3 个失败已定位为环境问题，4 个 skip 为既有的平台/依赖跳过。

### 1.4 隐私专项（本轮改动的直接证据）

```powershell
cd backend; python -m pytest tests/test_privacy_exposure.py tests/test_at_rest.py -q
```

```
45 passed, 1 warning in 8.35s
```

（改动前该两文件为 8 + 10 = 18 个用例；本轮净增 27 个，其中覆盖 B1 的逐字段矩阵、
B2 的保护结果状态、B3 的未知/不可读区分。）

### 1.5 Intelligence strict eval（CI 同款断言）

```powershell
cd backend; python -c "…from evals.runners.route_runner import run_route_eval, run_seven_turn…"
```

```json
{"exact": 1.0, "semantic": 1.0, "seven_exact": 1.0, "unsupported_blocked": 1.0}
```

### 1.6 R2 mandatory eval

```powershell
cd backend; python -m evals.r2_eval --check
```

→ exit 0；`heldout_exact 0.8333`、`failed_mandatory []`、`model_eval BLOCKED-EXTERNAL`
（详见 `CHENGZHU_V2_INTELLIGENCE_QUALITY_REPORT.md`）。

---

## 2. Frontend

依赖处理：工作树 `frontend/node_modules` 是指向主工作副本的 junction。首次运行 vitest 失败：
`@esbuild/win32-x64` 目录内**只有 package.json/README，缺 `esbuild.exe`**。
用 `npm pack @esbuild/win32-x64@0.25.12` 取回官方 tarball，仅把 `esbuild.exe` 补回该目录
（未改任何版本声明 / 锁文件）。补回后 `node node_modules/esbuild/bin/esbuild --version` → `0.25.12`。

### 2.1 类型检查

```powershell
cd frontend; node node_modules/typescript/bin/tsc -b --noEmit
```

→ `TSC_EXIT=0`（无输出）

### 2.2 单元测试

```powershell
cd frontend; node node_modules/vitest/vitest.mjs run --reporter=dot
```

```
Test Files  60 passed (60)
     Tests  431 passed (431)
  Duration  80.69s
```

### 2.3 生产构建

```powershell
cd frontend; node node_modules/vite/bin/vite.js build
```

```
dist/assets/index-h-LCbCDl.js   447.42 kB │ gzip: 130.81 kB
✓ built in 22.91s   (BUILD_EXIT=0)
```

### 2.4 Bundle budget

```powershell
cd frontend; node ./scripts/ui-v2-bundle-budget.mjs
```

```
Current {"eagerJsCssGzipKb":292.4,"totalGzipKb":477.1,"largestChunkGzipKb":127.3}
Bundle budget ok        (BUDGET_EXIT=0)
```

### 2.5 Playwright 功能 e2e（排除 @visual）

```powershell
cd frontend; $env:CI="true"
node node_modules/playwright/cli.js test --config=playwright.config.mjs --grep-invert "@visual" --reporter=line
```

```
3 skipped
67 passed (1.8m)        (E2E_EXIT=0)
```

覆盖内容见 `CHENGZHU_V2_INTELLIGENCE_QUALITY_REPORT.md` §4。

---

## 3. Desktop

```powershell
cd desktop; node --test *.test.js
```

```
# tests 39
# pass 39
# fail 0
# duration_ms 338.3289
```

---

## 4. Gates

| Gate | 命令 | 结果 |
| --- | --- | --- |
| 版本一致性 | `python scripts/check_release_version.py` | exit 0，`2.0.0-beta.10` / `PRERELEASE` |
| License / notices | `python scripts/generate_third_party_notices.py --check` | exit 0 |
| Bundle budget | `node scripts/ui-v2-bundle-budget.mjs` | `Bundle budget ok` |

---

## 5. 隐私自检的真实运行取样（本机 Windows）

在隔离临时 profile 中真实调用 `exposure.scan()`（真实 DPAPI 写入，非 mock）：

```
at_rest.available: True
resume_entries 行: (preview, resume_summary) 两个字段均为 Q1pIRFBBUEkx… 前缀的 DPAPI 信封
改动前 _resume_rows() → {"total": 1, "protected": 1}      （该文本长度恰好落进可解码区间）
改动后 _resume_rows() → protected=1 / exposed=0 / status=PROTECTED，fields 两列均 protected
```

长度扫描（探针 `$PI_SCRATCH_DIR/repro_old2.py`，未提交）证明旧算法在长度 ≥16 时
把「两列均已加密」判成明文；这正是本轮 P0-B1 的复现依据。

---

## 6. 本轮新增/修改的测试清单

```
backend/tests/test_privacy_exposure.py   （18 例 → 33 例：逐字段矩阵、聚合、verdict、BitLocker 盘符、端点）
backend/tests/test_at_rest.py            （10 例 → 22 例：保护结果状态、失败计数、单列原语、真实信封验证）
```

两文件均带 autouse fixture 复位进程内失败计数，避免测试间串扰。

---

## 7. CI（本分支真实结果，三轮）

| 轮次 | run | SHA | 结果 |
| --- | --- | --- | --- |
| 1 | `47380259159` | 58b6bb4 | **failure** — 环境漂移：Playwright 不支持 `ubuntu26.04-x64`；backend 死在 pytest 收集期（PortAudio 无音频服务器） |
| 2 | `47391691707` | 15730d6 | 修 CI runner 后：`frontend` / `desktop` / `dependency-security` / `hva` / `e2e-visual` / `e2e-playwright` **success**；`backend` **failure**（2 个新测试写成了 Windows 断言，见下） |
| 3 | `47395043919` | 26d3a58 | **10/10 job success**：`backend`、`frontend`、`desktop`、`hva`、`e2e-visual`、`e2e-playwright`、`e2e-smoke`、`packaged-smoke`、`dependency-security`、`ci-gate` |
| 4 | `47476099937` | 46c5b5f | 首次 `hva` **红**（单点：`onboarding-goal sizes=4 ink=0.635`）、`ci-gate` 连带红，其余全绿；`gh run rerun --failed` 后 **hva success / ci-gate success / CI success** |

第 4 轮必须写清：该提交只改文档，前端字节与第 3 轮完全相同，所以这**不是**改出来的红，
而是 **HVA 在 `onboarding-goal` 这个面上的测量抖动**（同一份代码两次运行一红一绿）。
这不能被「重跑过了」掩盖：它意味着自动 HVA 在该面上不是确定性的，产品所有者签收前应当知道。
本轮**没有**调整阈值、没有删掉该面、也没有更新任何基线。

第 3 轮的含义：

- 后端全量套件在 Linux 上通过（含 1529+ 例与本轮新增的隐私/策略用例）。
- **HVA（18 面 × 5 视口）在 CI 上真实通过** —— 上一轮它连浏览器都装不上。
- **视觉回归（Linux 基线）通过**：包含改文案后的 Settings —— 说明这处文案不在被截图捕获的区域，
  因此没有出现「改文案 → 基线红」的连带问题（这一点是实测，不是推测）。
- **e2e-playwright（67 例）、e2e-smoke（真实后端启动）、packaged-smoke（Windows 侧普通用）全部通过**。

第 2 轮那两个失败是本轮的**测试缺陷**（不是产品缺陷），已修复并写进第 3 轮：

```
tests/test_at_rest.py::test_protection_failure_is_recorded_and_says_why
  → Linux 无 ctypes.windll，记录到的是 AttributeError 而非 patched 的 DPAPI 文案
tests/test_privacy_exposure.py::test_volume_root_follows_the_data_directory
  → 断言写死反斜杠，Linux 上 os.sep 是 '/'
```

修复方向是**让断言表达真正的不变量**（「记录了原因」「分隔符跟随平台」），不是放宽断言。

### 7.1 CI runner 变更（这是本轮唯一的 CI 配置改动）

`ubuntu-latest` → `ubuntu-24.04`（`ci.yml` 9 处、`update-visual-snapshots.yml` 的默认输入与 3 处回退）。
理由：镜像升级到 26.04 后，Playwright 1.58.2 拒绝安装 chromium，PortAudio 也拿不到音频服务器，
**任何 PR 都会在跑仓库代码之前失败**。发布类工作流（`release.yml`、`publish-*.yml`）未改：
它们不装浏览器、不需要音频。

---

## 8. Packaged Runtime（本轮真实构建并运行）

### 8.1 Sidecar（PyInstaller，本机 Windows）

```
python scripts/build_sidecar.py --clean
→ sidecar ready: build\sidecar\chengzhu-backend\chengzhu-backend.exe   (BUILD_EXIT=0)
```

构建脚本强制 provenance：安装集合必须与 pip `--report` 完全一致，否则拒绝出包
（本轮第一次跑就因此报错，详见 §8.3）。

### 8.2 Packaged smoke（真实 exe + 真实前端 dist）

```
python scripts/packaged_smoke.py \
  --exe build\sidecar\chengzhu-backend\chengzhu-backend.exe \
  --frontend-dist frontend\dist --report packaged-smoke.json
→ {"passed": true}   (SMOKE_EXIT=0)
```

通过的检查项（原文取自报告）：

```
fresh_first_run_ok              = True
conversation_ask_grounded       = True
conversation_global_search_grounded = True
conversation_continue_reviewed_truth = True
conversation_export_scoped      = True
restart_seconds                 = 3.06
pack_persisted_after_restart    = True
conversation_pack_persisted_after_restart = True
conversation_history_persisted  = True
conversation_reviewed_truth_persisted = True
conversation_schema_version     = 13 (expected 13)
conversation_diagnostics_healthy = True
install_dir_unchanged           = True
user_data_layout                = cache / config / data / logs / sidecar-stdout.log
license_bundled                 = True
```

含义：打包后的后端**在没有 Python 环境的假设下**确实启动、落数据到用户目录而不是安装目录、
重启后 pack / 历史 / 复盘事实仍在、schema 13 对齐。这是本轮唯一来自「打包运行时」的证据。

### 8.3 这一轮暴露的真实缺陷（已修复）

第一次 packaged smoke 直接失败，sidecar 永远不 ready：

```
TypeError: get_logger() takes 1 positional argument but 3 positional arguments
(and 1 keyword-only argument) were given
  File "fastapi/telemetry/_asgi.py", line 332, in __call__
```

根因：`requirements.txt` 只写了 `fastapi>=0.104.0,<1.0`，当天全新安装解析到
**fastapi 0.165.1 + opentelemetry 1.46.0**；从 otel 1.46 起 `get_logger` 的参数变成 keyword-only，
而 0.165.1 仍按位置传参 → **每个请求都抛 TypeError**。
开发用的 venv 是 fastapi 0.143.3 + otel 1.45.1，所以测试一直是绿的。

也就是说：**这不是打包问题，是「今天新装一个成竹」会拿到一个永远起不来的应用**。
已把这一对钉死（`fastapi==0.143.3`、`opentelemetry-api==1.45.1`，附注释解释为什么），
重建 sidecar 后 smoke 转绿。

### 8.4 Electron 安装包（本机无法构建；CI 已构建成功）

本机：

```
npm run dist:win
→ 'desktop/node_modules/app-builder-bin/win/x64/app-builder.exe' is not recognized
  spawn … ENOENT
```

本机 node_modules 里的可执行文件被环境（杀毒/清理）剥掉了 —— 与 `esbuild.exe`、
`chrome-headless-shell.exe`、`git-remote-https` 缺失是同一现象。所以安装包**不在本机构建**。

CI（`Release` 工作流，Windows runner，`--publish never`）：**run `47397780005` = success**，产出两个 artifact：

```
chengzhu-windows-release        502,507,448 B   (installer + portable + sidecar)
chengzhu-runtime-ui-evidence     55,796,176 B   (packaged runtime UI 截图)
```

**没有在本机核实它们**：本机对该 artifact 的下载速率实测约 **36 KB/s**
（10 分钟只拿到 21.5 MB / 55.8 MB），502 MB 的发布包需要数小时，超出本轮预算。
因此：

- 「安装包能构建出来」= **CI 实证**；
- 「安装 → 升级 → 卸载在本机跑通」= **未验证**，不得声称；
- 文件名与 SHA256 一律以该 run 的 artifact 为准，本报告不预先写死。

未签名 = 未签名（`signAndEditExecutable: false`，无证书）。

### 8.5 包体瘦身（本机实测，三条都做了）

**先纠正一条我写错过的判断**：上一版说 `onnxruntime`（44 MB）「只被 opt-in 的 OCR 用」是错的。
`rapidocr-onnxruntime` 在 `requirements.txt` 里是**注释掉的**，根本没有被打包；
那 44 MB 的 onnxruntime 是 **faster-whisper 的 VAD 依赖**。也就是说本地 ASR 全家（ctranslate2 62.5 +
onnxruntime 44 + PyAV ~50 + tokenizers/hf_xet 16.6 ≈ 190 MB 未压缩）是一个整体。

据此做了三条：

| 改动 | 位置 | 效果 |
| --- | --- | --- |
| 本地 ASR 默认不打包，改成 `--with-local-asr` 可选 | `packaging/chengzhu-backend.spec`、`scripts/build_sidecar.py` | sidecar **297.8 → 99.9 MB**（−197.9） |
| 打包 ASR 时剔除只用于视频编码的 PyAV 库（x265 / SvtAv1 / aom / vpx） | 同上（`a.binaries` 过滤） | 仅影响 --with-local-asr 构建；麦克风音频解码走 avcodec/swresample，未动 |
| Electron 只发 zh-CN / en-US 两种语言包 | `desktop/package.json`（`electronLanguages`） | 语言包 **46.4 MB（55 个）→ 2 个**，解压后 −44 MB |

实测结果（同一台机器、同一份源码）：

```
                        before      after       delta
sidecar (unpacked)      297.8 MB    99.9 MB     −197.9 MB
Chengzhu-Setup-x64.exe  198.8 MB    138.9 MB    −59.9 MB  (−30%)
Chengzhu-Portable.zip   264.3 MB    181.6 MB    −82.7 MB
installed (unpacked)    656.7 MB    413.5 MB    −243.2 MB
artifact (CI zip)       502.1 MB    （随以上三者一起变小）
```

瘦身后的安装包 **138.9 MB**，与「askcc 140 多 M」同一个量级，且比之前小 60 MB。
剩下的主要重量：Electron 运行时（约 90 MB 压缩）+ openblas 19.6 MB（numpy 的 BLAS）+ pdfium 7.5 MB（简历 PDF 渲染）。

**能力影响（上一版的写法已被本轮取代）**：精简包不再包含本地语音识别，但用户不再「没有出路」——
设置 → 语音 → 本地语音识别 里有一键下载安装（见 §8.6）。未安装时选「本地 whisper」会得到明确提示
（`services/stt/engines.py`：`本地语音识别组件尚未安装。请在 设置 → 语音 → 本地语音识别 中一键下载安装…`），
外部流式 ASR（通用/豆包等）完全不受影响。
**真实麦克风音频仍未跑过**（本机无麦克风与授权录音材料），所以本地 ASR 这条只到「真实模型真实解码
合成音频」的强度，不是「真人面试录音」的强度。

瘦身后的完整验收（本机，全部真实执行）：

```
silent install  Setup.exe /S /D=<temp>     exit 0, 36s, 413.5 MB
installed smoke packaged_smoke.py          passed: true（schema 13, intel 4, notices bundled）
launch          Chengzhu.exe               窗口标题「成竹」，chengzhu-backend 进程在跑，用户数据目录已建
uninstall       Uninstall Chengzhu.exe /S  exit 0，安装目录 0 文件，用户数据保留
installer sha256                           0a2ecba287ddbd43ac0e88724a0183d20ee3d9ce5ecc9e566b0424f86ef63973
portable  sha256                           9d51e581196980310a9d3d7dcc70c7863209a9f809adb5e4e0dc2469a95df73f
```

### 8.6 本地语音识别：设置里一键下载安装（本轮新增，本机真实跑通）

**需求**：安装包继续精简（不带本地 ASR），但用户能在设置里一键把本地语音识别下载安装到合适位置。

**做法**：一键下载的不是我们托管的压缩包，而是 **PyPI 上固定版本的官方 wheel 清单**（17 个，
78,032,643 字节 = 78.0 MB），版本与本机验证用的 `build/sidecar-venv` 一致（cp313/win_amd64）。
清单在 `backend/services/stt/asr_pack_manifest.py`，由 `scripts/gen_asr_pack_manifest.py` 从 pip 的
解析报告生成（URL/大小/SHA256 全部来自 PyPI 元数据，不手写、不在运行时猜）。
安装落到 `<用户数据>/cache/asr-pack/v1/site-packages`（即 `%APPDATA%\Chengzhu\cache\...`），
模型落到同级的 `models/`；随后该目录插入 `sys.path[0]`，并对每个含 DLL/.pyd 的目录
`os.add_dll_directory`。决策与取舍见 `docs/architecture/LOCAL_ASR_PACK_DECISION.md`。

**入口**：设置 → 语音 →（本地 whisper）`LocalAsrPackCard.tsx`：显示大小 → 一键安装 → 按阶段显示进度
（`正在下载组件 x/17`、`正在下载 base 语音模型`）→ 完成显示已安装 + 卸载按钮；失败显示后端错误 + 重试。
后端三个路由：`GET /api/stt/local-pack`、`POST /api/stt/local-pack/install`、`POST .../uninstall`。

**本机真实验证（不是模拟）**：

```
下载安装（scripts/verify_asr_pack.py --stage install）
  17 wheels / 78.0 MB 全部下载并逐个校验 size+SHA256      最终 state=ready
  整包耗时 256.1 s（含 HF 侧 tiny 模型 78 MB，hf-xet 下载+重建两段进度）
  installed=True importable=True files=17 bytes=78032643
  faster_whisper -> ...\cache\asr-pack\v1\site-packages\faster_whisper\__init__.py   （确实来自 pack）
模块来源与版本（scripts/verify_asr_pack.py --stage imports）
  ok faster_whisper 1.2.1   ok ctranslate2 4.9.2   ok onnxruntime 1.32.0   ok tokenizers 0.23.3
  ok av 19.0.2  [pack]      ok numpy 2.2.4  [host]（侧车固定 2.5.5，见 §8.7）
  真实解码 1.00 s 音频（含 VAD/onnxruntime）成功，models 目录为 HF 标准 cache 布局
路由接线（FastAPI TestClient，真实 lifespan）
  GET /api/stt/local-pack -> 200，字段齐全；bundled 构建下 install/uninstall -> 400 且文案明确
```

**过程中发现并修掉的三个真缺陷**（都不是「测试变绿」式修补）：

1. **持锁调 `status()` 死锁**：重复点安装时 `start_install` 在 `_state_lock` 内返回 `status()`，
   而 `status()` 又要拿同一把锁 → API 线程永久卡住。测试 `test_start_install_is_single_flight` 直接复现。
2. **装完包后 `bundled()` 误判为 True**：它原来是「能不能 import」，装了包当然能 import，
   于是卡片消失、卸载接口返回「该组件来自安装包」。改成「看模块来源是否在 pack 目录内、且只探测一次」，
   补测试 `test_installed_pack_is_installable_not_bundled`。
3. **瞬时断线毁掉整次安装**：本机第一次真实跑就撞上
   `SSL: UNEXPECTED_EOF_WHILE_READING`（第 3 个 wheel），整包直接失败。改为单文件 3 次重试
   （退避 2 s/4 s），并补 `test_transient_failure_is_retried` / `test_persistent_failure_reports_error`。

**顺带修掉一个与瘦身相关的回归**：精简包不再携带 cuBLAS/cuDNN，而 `_best_device()` 只要检测到
显卡就返回 `cuda`。本机实测 `WhisperModel(device="cuda")` 在只有 pack 的环境里直接抛
`RuntimeError: Library cublas64_12.dll is not found`，而模型构造原本不在任何回退保护内——
**有 N 卡的用户会加载失败**。已改为「构造失败且属于 CUDA 类错误 → 回退 CPU int8」，
并补 `test_whisper_cuda_load_failure_falls_back_to_cpu` / `test_whisper_load_error_is_not_hidden`。

**测试**：`backend/tests/test_asr_pack.py` 22 项（本地 HTTP 服务器喂假 wheel，不联网；覆盖 SHA256/大小
不符拒绝、zip 逃逸拒绝、`.data/purelib` 归位、失败保留旧包、staging 清理、幂等、卸载、进度上报、
断线重试），`backend/tests/test_stt_whisper_cpu_fallback.py` +2；
前端 `LocalAsrPackCard.test.tsx` 6 项。全量：backend **1560 passed**（0 failed），前端 `tsc -b` 通过、vitest **437 passed**。

**未执行（不得视为通过）**：真实麦克风/真人录音（无设备与授权素材）；旧版本升级到本版本的升级路径安装
（本机无旧安装包）；**本机没有重新构建安装包**——本轮改动落在 backend（新的 pack 模块与路由）与
frontend（设置面板），sidecar 必须重新编译后才进入安装包。已在提交 `9eecdb0` 上跑过一次 Release：
CI run `47501128207`（windows job success）重新产出了安装包 artifact（`chengzhu-windows-release`），
该提交的 CI run `47501128171` 为 10/10 success；发布步骤按分支策略 skipped（`Create draft GitHub Release`
/ `Publish verified GitHub Release` 均 skipped）。§8.5 已交付的那份 138.9 MB 本地 exe 仍是改动前的，
体积结论不变但这个功能需要取新 artifact（GitHub 下载在本机约 36 KB/s，这是上一轮就记录过的阻塞项）；
「应用正在运行时替换组件」只按代码路径处理（会提示退出后重试），未实测文件占用场景。

### 8.7 冗余清理（本轮复查，逐项有据）

把「有没有冗余」当成一个具体问题查了一遍，四类都改了，且都不是凭感觉裁：

| 位置 | 冗余 | 证据 | 处理 |
| --- | --- | --- | --- |
| pack 清单 | 8 个 wheel 是冻结运行时**本来就带**的：numpy / packaging / PyYAML / anyio / click / idna / typing-extensions / h11，共 **13.2 MB**（numpy 12.57 MB） | `pyi-archive_viewer -r -b build/sidecar/chengzhu-backend/chengzhu-backend.exe` 列出的模块表，加上 PyInstaller 6 的 `sys.path_hooks` 机制：pack 的 `sys.path[0]` 虽优先，但后端启动时这些模块**已经进 `sys.modules`**，pack 里那份永远不会被 import | 生成器加 `ALREADY_IN_THE_FROZEN_RUNTIME` 白名单，**91.3 MB → 78.0 MB（−14.5%）**；清单里留 `EXCLUDED_AS_ALREADY_BUNDLED` 便于复核，并有单测守住「两边不许重复」 |
| 后端 API | `status()` 里的 `models_cached`（每次轮询做 9 次目录扫描、前端从未使用）、`schema`、`installed_at`、`needs_download`、以及只用一次的 `_ensure_models_dir()` 包装 | 前端卡片实际读取的字段清单 | 全部删除；换成**更有用**的一条：安装结束后 `verify_runtime()` 真 import numpy/ctranslate2/onnxruntime/av/faster_whisper，任一失败即报错，不再把「下载完」当「能用」 |
| 前端 | `api.ts` 里三个函数**同时**以 `export function` 和 `api` 对象条目存在，而全仓只有卡片在用（且走 `api.*`），文件本身的惯例也是 `api` 内联箭头 | `grep` 显示无其它引用 | 删掉独立导出，统一成 `api.*` 内联，和 `getConfig` 一个风格 |
| 工作区 | `dist/asr/` 下与 `scripts/` 重复的一次性 harness（`gen_manifest.py`、`e2e_local_asr.py`、`check_pack_imports.py`、`check_routes.py`、`probe_cuda.py`、清单副本、pip 报告） | `git check-ignore dist/` | 删除；可复现的只保留仓库内 `scripts/gen_asr_pack_manifest.py` 与 `scripts/verify_asr_pack.py` |

顺带记录一个查证结果（不是冗余，但影响判断）：**VAD 不是冗余**——`engines.py` 的正式转写路径确实用
`vad_filter=True`，所以 onnxruntime（16.7 MB）必须留着；`av`（28.2 MB）被 `faster_whisper.audio`
模块级 import，也无法省。

精简后的真实复测（同一台机器，删除旧目录重来）：install 阶段 **17 wheels / 78.0 MB / 256.1 s /
state=ready / files=17 / bytes=78032643**；imports 阶段 5 个 ASR 模块全部来自 pack 且版本与清单一致，
`numpy 2.2.4` 来自宿主（侧车固定 2.5.5，见下），**真实解码仍成功**——这也顺带证明 pack 里的
ctranslate2/onnxruntime 与 2.2.x 的 numpy 运行时兼容（不依赖侧车版本的巧合）。

### 8.8 本机重打安装包：做到了什么、卡在哪（可复现）

这一轮按「要一个**带此功能**的本地安装包」把打包链路完整跑了一遍，结论分两半。

**跑通的部分（真实执行）**

- sidecar 重建 3 次（`scripts/build_sidecar.py --clean --python <py3.13.16>`），最终 **100.0 MB / 855 文件**，
  provenance 校验通过。`--clean` 是必须的：复用旧 venv 会因 pip 报告不覆盖已装环境而报
  `pip artifact provenance does not cover final environment distributions: ...`。
- 前端 `npm run build`：**14.2 MB / 54 文件**，`tsc -b` 通过。
- electron-builder 的 NSIS / winCodeSign 下载问题**已解决**：三个包（1.29 / 0.73 / 5.37 MB）用
  `Invoke-WebRequest` 直接下好（合计 ~40 s），再用 `ELECTRON_BUILDER_BINARIES_DOWNLOAD_OVERRIDE_URL`
  指到本地 HTTP 服务；electron-builder 自带下载器会在同样网络下 600 s 超时。

**第一次尝试卡住：Electron 运行时下载**

```
downloading url=https://github.com/electron/electron/releases/download/v41.10.7/electron-v41.10.7-win32-x64.zip size=143 MB parts=8
Timeout awaiting 'request' for 600000ms
%LOCALAPPDATA%\electron\Cache -> 9.2 MB 的 .zip + 7 个 .part，合计约 57 MB / 143 MB
```

GitHub release 资产在这台机器上只有 **6 KB/s**（实测 128 MB 请求 45 s 只到 0.28 MB），
两套工具链（junction 的 electron 41.10.7 / 干净 `npm ci` 的 42.11.18）都停在同一处。

**换镜像后打通（本次做法，可复用）**

- Electron 42.11.18 从 `npmmirror.com/mirrors/electron/` 取：**142.5 MB / 14 s（10.6 MB/s）**，
  解包后 `electron.exe` 版本确认为 42.11.18，再用 `--config.electronDist=` 直接指向解包目录，
  electron-builder 不再自己下载。
- NSIS / winCodeSign 从 GitHub 单线程 `Invoke-WebRequest` 下载（1.29 / 0.73 / 5.37 MB，共约 40 s），
  用 `7za` 解包后通过 `ELECTRON_BUILDER_NSIS_DIR` 与 `ELECTRON_BUILDER_NSIS_RESOURCES_DIR` 指给
  electron-builder（`elevate.exe` 在 NSIS bundle 根目录、`plugins/x64-unicode/` 在 resources 目录）。
  注意：用 `ELECTRON_BUILDER_BINARIES_DOWNLOAD_OVERRIDE_URL` 指向 `http://127.0.0.1:8791` 会失败在
  `mkdir ...\eb-cache\127.0.0.1:8791\...`——缓存目录名里不能有冒号。

**本机产物与完整验收（全部真实执行）**

```
Chengzhu-Setup-x64.exe      150.10 MB  sha256 2a1424fab4268b1048b894faaf1ebb01c92a22d06e6b90c91a8b336c545b0701
Chengzhu-Portable-x64.zip   187.70 MB  sha256 f8a30f2658339ea5eede582613d2c49786cc20a37e8a53ceb95710c7f6b13e85
静默安装  /S /D=...         exit=0, 29.5 s, 425.8 MB / 936 文件, Chengzhu.exe 产品版本 42.11.18
安装布局                    resources\backend\chengzhu-backend.exe + resources\frontend-dist\index.html
                            + resources\LICENSE + resources\THIRD_PARTY_NOTICES.md 全部存在
scripts/packaged_smoke.py   针对**已安装**目录跑：passed=true，license_bundled=true，third_party_notices_bundled=true
启动应用                    窗口标题「成竹」，进程 Chengzhu ×5 + chengzhu-backend，用户数据目录生成（79 -> 90 文件）
已安装后端的本功能           GET  /api/stt/local-pack -> bundled=false, wheels=17, pack_bytes=78032643
                            POST /api/stt/test -> 「…一键下载安装，或改用外部流式 ASR 提供方。」
                            （不含「约 91 MB」——文案修复确实进了产物）
静默卸载  /S                 exit=0, 6.7 s, 安装目录消失、0 残留文件, 用户数据 90 文件保留
```

安装包未签名（`signAndEditExecutable: false`，本机无证书），SmartScreen 行为取决于用户环境；
正式分发仍应走 CI 的签名流程。

**这次实测又暴露一个真缺陷（已修）**：`uninstall()` 原来是「先 `rmtree` 再校验」，被占用时已经把
pack 删掉一半——`pack.json` 被删 → `installed=False`，但文件还在（正是我在 ADR 里禁止的「静默半删」）。
现在先判断 `runtime_loaded()`（只看 faster_whisper/ctranslate2/onnxruntime/av，不看始终随侧车内置的
numpy），占用时**一个字节都不删**并明确提示「请退出成竹后重新打开再卸载」；
新增 `test_uninstall_refuses_when_runtime_is_loaded`。同时把 engines 里写死的「约 91 MB」去掉
（实际已 78 MB，且设置页本来就动态显示体积）——这条过期文案就是从冻结点日志里读出来的。

## 9. 仍未执行项（不得视为通过）

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 安装（installer 静默安装到临时目录 + 安装后再跑 smoke） | **CI 已覆盖且通过** | `release.yml` 的 *Clean installer replay on fresh Windows runner*：`Chengzhu-Setup-x64.exe /S /D=<temp>`（失败重试 3 次），校验 `Chengzhu.exe` / `resources/backend/chengzhu-backend.exe` / `resources/frontend-dist`，再对**安装后的**布局跑 `packaged_smoke.py`，结果落 `clean-install-replay.json` / `clean-install-smoke.json` |
| 在本机安装一遍 | 未在本机执行 | 本机无法构建 installer；CI artifact 下载速率 36 KB/s（502 MB ≈ 4 小时） |
| 升级（从 v1.4.2 / beta.10 就地升级） | **未覆盖** | 工作流没有升级路径；需旧版本安装包 + 升级脚本 |
| 卸载 / 重装 / 数据保留 | **未覆盖** | `release.yml` 中无 uninstall 步骤（全仓库检索无 `uninstall`）；`deleteAppDataOnUninstall: false` 只是配置声明，未实测 |
| 真实 Windows 音频链路（USB/内置/系统音频/蓝牙/拔插） | 未执行 | 需真实设备与授权录音材料 |
| 睡眠/唤醒、崩溃恢复、长会话 soak | 未执行 | 需长时间运行；`scripts/soak_sim.py --hours 3` 在 CI 里跑 |
| 迁移矩阵 `scripts/v2_local_migration_matrix.py` | 未执行 | 需真实旧结构 DB；CI backend job 覆盖迁移测试 |
| 真实 Pilot workspace | 未执行 | 无真实授权 cohort（`BLOCKED_HUMAN`） |
| 视觉回归的本机复现 | 不可行 | 仓库只有 linux/darwin 基线；本轮改由 CI 在 linux 上执行并通过 |
| npm audit / secret scan（本机） | 未执行 | CI `dependency-security` 通过；本轮改动无新增凭据 |
| macOS 任何声明 | 未执行 | 无平台环境（`BLOCKED_PLATFORM`） |

---

## 10. 一句话结论

本机可执行的全部工程项都已真实跑过：后端全量、隐私与策略专项、前端类型/单测/构建/预算、
真实浏览器 e2e、打包 sidecar 与 packaged smoke、CI 三轮（最后一轮 10/10 绿）。
不能在本机完成的（安装包构建、真实设备音频、真实账号、真实用户）逐条写明原因，
没有用替代证据顶替。
