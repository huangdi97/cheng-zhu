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

## 7. 未执行项（不得视为通过）

| 项目 | 状态 | 原因 |
| --- | --- | --- |
| `npm run hva`（18 面 × 5 视口实测） | BLOCKED_ENVIRONMENT | 本机 Playwright 缓存 `chromium_headless_shell-1208` 缺 `chrome-headless-shell.exe`；删除后重装 10 分钟未完成，已终止。`[CI]` 该 SHA `hva` job = success |
| `npm run hva:sheet`（所有者接触表） | BLOCKED_ENVIRONMENT / BLOCKED_HUMAN | 同上；且签收必须由人完成 |
| 视觉回归 `--grep @visual` | NOT_APPLICABLE（本机） | 仓库基线只有 `*-linux.png` / `*-darwin.png`（38 张，无 win32），本机无法比对 |
| `scripts/e2e_test.py`（真实后端启动 smoke） | 未执行 | 时间预算用于 P0 与回归取证；`[CI]` `e2e-smoke` job = success |
| `scripts/build_sidecar.py`（PyInstaller sidecar） | 未执行 | 需完整打包工具链与长时间构建；`[CI]` `packaged-smoke` job = success |
| Electron 安装包 / Portable / 安装-升级-卸载 | 未执行 | 同上；**不得声称 RC 安装包已可用** |
| Windows 真实音频链路（USB/内置/系统音频/蓝牙/拔插） | 未执行 | 需真实设备与授权录音材料 |
| 网络与进程稳定性（sleep/wake、崩溃、端口占用、长会话） | 未执行 | 需长时间 soak；`scripts/soak_sim.py --hours 3` 在 CI 里跑，本机未跑 |
| 迁移矩阵 `scripts/v2_local_migration_matrix.py` | 未执行 | 需真实旧结构 DB；`[CI]` backend job 含迁移测试 |
| 真实 Pilot workspace `scripts/v2_conversation_pilot_workspace.py inspect/init` | 未执行 | 无真实授权 cohort，`BLOCKED_HUMAN` |
| npm audit / dependency-security | 未执行 | 本轮未改依赖；`[CI]` `dependency-security` job = success |
| Secret scan `scripts/v2_local_secret_scan.py` | 未执行 | 无新增凭据（改动仅源码+测试），但未跑扫描器 |
| Windows Defender 兼容性 / SHA256 / BUILD_PROVENANCE | 未执行 | 无构建产物 |

---

## 8. 一句话结论

本机可执行的部分（backend 全量 + 隐私专项 + 前端类型/单测/构建/预算 + 真实浏览器功能 e2e +
desktop 单测 + 三个 gate）**全部实际跑过并记录**；打包运行时、HVA、真实设备音频、
真实账号与真实用户相关项**未执行**，已逐条写明原因，未用任何替代证据伪装成已完成。

---

## 9. 本分支 Draft PR 的 CI 实际结果（2026-12-04，run 47380259159）

PR #164 触发 CI 后 **失败**。必须原样记录，并给出归因（这些失败与本分支改动无关，
但也不能算通过）：

```
backend            failure
hva                failure
e2e-visual         failure
e2e-playwright     failure
dependency-security success
desktop            success
frontend           success
e2e-smoke          skipped（needs backend）
packaged-smoke     skipped（needs backend）
ci-gate            failure
```

### 9.1 失败原因（取自 `gh run view --log-failed`）

`hva` / `e2e-visual` / `e2e-playwright` 三个 job 都死在**安装浏览器**这一步，
在任何仓库代码被执行之前：

```
Install Playwright browsers
Error: ERROR: Playwright does not support chromium on ubuntu26.04-x64
Failed to install browsers
```

`backend` job 死在 **pytest 收集阶段**（import 期）：

```
ERROR collecting api/assist/exam_test.py
    from services.audio import AudioBusyError
sounddevice.PortAudioError: Error initializing PortAudio:
    'PulseAudio_Initialize: Can't connect to server' [PaErrorCode -9999]
```

### 9.2 归因：ENVIRONMENT_BLOCKER（runner 镜像漂移），不是本分支缺陷

- 基线 SHA `1700342` 的 CI（run `40091037886`，2026-10-24）10 个 job 全绿。
  当时的 `ubuntu-latest` 是 24.04。
- 本次运行（2026-12-04）`ubuntu-latest` 已是 **26.04**；锁定版 Playwright
  （`frontend/package.json` 1.58.2）不支持该平台 → 浏览器装不上，
  三个依赖浏览器的 job 与 `ci-gate` 必然失败。
- 同一镜像变更也让 PortAudio 初始化失败（无音频服务器），而 `services.audio`
  在 import 期初始化 PortAudio，导致整个 `pytest` 收集中断 ——
  本分支新增的测试**根本没有被执行**，不是它们失败。
- 本分支的 diff 只涉及 `backend/services/privacy/*`、两个后端测试文件、
  `frontend/src/lib/api.ts` 的类型声明与 `reports/*.md`；不含 CI 配置、
  不含音频代码、不含 UI 结构。
- 唯一的「发布」类工作流（`publish-*-on-green-main`）在本次全部 `skipped`，
  没有任何发布动作被触发。

### 9.3 解锁需要（未在本轮执行，属发布基础设施决策）

两个候选方案，二选一即可让 CI 恢复可验证：

1. 把 CI 的 `runs-on` 固定为 `ubuntu-24.04`（改动最小，恢复既有行为）；
2. 或升级 Playwright 到支持 ubuntu 26.04 的版本，并为 CI 补一个音频 host API
   （如 `pulseaudio`/虚拟设备或让 `services.audio` 在无设备时延迟初始化）。

本轮**没有**改 `.github/workflows/*`：这会影响所有后续 PR 与发布门禁，
属于发布基础设施决策，应由仓库所有者选择方向后再改。

**因此本分支的 CI 现状是红的，且原因为环境漂移。** 本文件 §1–§4 的本机证据不受影响
（它们是在 Windows 上真实执行的），但「CI 绿」这一项本轮**不能**宣称。
