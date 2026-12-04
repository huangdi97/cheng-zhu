# Chengzhu V2 — Final Reality Report（Production Candidate Convergence，Round 1）

本文件是本轮的唯一结论页。其余五份报告是证据；若两者冲突，以本文件与本轮真实命令输出为准。

---

## A. Repository Truth

| 项目 | 值 |
| --- | --- |
| Initial HEAD（本轮起点） | `1700342684666ff189c7066b5575ca9bdf208384`（= `origin/main`，= `gh api` branches/main） |
| Working branch | `feat/chengzhu-v2-production-candidate-convergence` |
| Commit 1（隐私 P0 修复 + 5 份报告） | `f2d626cb1e361c8899ba36391d5d29962b02cfc2` |
| Commit 2（本文件） | 本分支 head（`git rev-parse HEAD`；PR 正文同样记录） |
| Final HEAD | 同上 |
| Working tree | 干净（除被 `.gitignore` 覆盖的 `node_modules` junction 与 `frontend/dist`） |
| `origin/main` | 未变动，仍为 `1700342`（本轮**未**合并、**未**推送 main） |
| Public stable | `v1.4.2`（未变动） |
| Public beta | `v2.0.0-beta.10`（未变动，tag `a6a6733` 未移动、资产未替换） |
| Release candidate identity | **无**。本轮没有产生任何发布候选构建；`v2.0.0-beta.11` 只是指令里的建议，未采取任何版本动作 |
| PR | Draft PR（body 记录真实状态；未请求合并） |

### A.1 Git 纪律执行情况

- 未 `reset --hard`、未删除未提交文件、未覆盖用户代码、未 force push、未移动公开 Tag。
- 用户原工作副本 `E:\AI\面试助手`（分支 `feat/chengzhu-v1.3-goal-centered-experience`，HEAD `699fafe`）
  的脏状态保持原样；本轮全部工作在 `.runtime/pc-wt` 隔离工作树里完成。
- 零版本号变更 → 不会触发 `publish-current-version-on-green-main` 的自动公开发布。
- `.github/RELEASE_HOLD` 不存在；本轮也没有创建它（因为本来就没有发布动作）。

---

### A.2 本地提交与远端提交的 SHA 映射

推送方式必须说明：本机 git 缺少 `git-remote-https`（见 §G），因此分支是用 GitHub REST API
（`git/blobs` → `git/trees` → `git/commits` → `git/refs`）按同样的树推送的。
API 生成的提交带服务器端 committer 信息，因此**远端 SHA 与本地 SHA 不同**，但**树完全一致**
（已用 `local tree == remote tree` 校验通过）：

```
local  commit 1  f2d626cb1e361c8899ba36391d5d29962b02cfc2
remote commit 1  3ebb6ddb2c362dc09570b919c6cc920628e1bd68

local  commit 2  f971d563036449f412965905f7ec05421397977c
remote commit 2  58b6bb47693cbbf0db1d5a3cc5e75665b5368dea

local  tree      a83a42b2f92511a65e1c0a26ee820d81ae65f13c
remote tree      a83a42b2f92511a65e1c0a26ee820d81ae65f13c   ← 一致
```

`compare 1700342...58b6bb4` 的实际文件清单为 5 modified + 6 added（共 11 个文件）。
本节由第三个提交（远端 head）追加，只记录映射关系，不改动任何测试或产品代码。

## B. Design Closure

按 `CHENGZHU_V2_DESIGN_RUNTIME_GAP_AUDIT.md` 的 30 项矩阵归纳：

**已实现且本轮自动化验证（AUTOMATED_VERIFIED）**

- PRIV-1/2 简历原件与简历文本列 DPAPI 静态加密（win32 真实加解密往返）。
- PRIV-3 暴露自检：逐字段判定 + 逐字段验证 + 未知独立成档（**本轮修复 P0-B1/B3**）。
- PRIV-4 加密失败可观测、不伪装成功（**本轮修复 P0-B2**）。
- INT-1 严格路由（exact 1.0）；INT-3 Fast Cue/SILENT 状态机；INT-4 SILENT 一级决策；INT-5 来源归属。
- IV-1/2 Interview 主循环与 blocker-first Preflight（浏览器回路）。
- CV-1/2/3/4 Conversation 主循环、对象生命周期、Guidance 车道、二次授权外发。
- EXT-1/2 六类连接器 fail-closed 与「未知结果不可重试」（mock 账号）。
- UI-3 a11y；REL-1 版本一致性；REL-2 License/third-party；REL-6 不触发公开发布。

**本轮修复**

- 隐私三连（见上）。具体：`exposure._resume_rows` 的两列拼接判定、未知→干净的判定、
  BitLocker 查错盘、不可读与不存在混淆、加密失败静默。

**本轮新增**

- `at_rest` 的单列审计原语（`envelope_bytes` / `looks_protected_text` / `looks_damaged_text` / `verify_text`）。
- `at_rest` 的保护结果模型（`Protection` / `TextProtection` / `ASSET_POLICY` / `failures()`）。
- 27 个新测试 + 两文件 autouse 失败计数复位。
- `/api/privacy/exposure` 的新字段与前端类型同步（`unknowns`、`databases.status/files/wal_bytes/shm_bytes`、
  `resume_rows.fields/per-field counts`、`disk_encryption.volume`）。
- 6 份报告。

**尚未验证（有实现但无真实运行时/真实账号/真实人）**

- INT-6 真实 provider 延迟与质量（BLOCKED_EXTERNAL，无 key）。
- IV-3 Interview 侧 Reflection → Prepare 的真实纵向改变（只有 Conversation 侧浏览器证据）。
- EXT-3 真实账号 replay（BLOCKED_ACCOUNT）。
- REL-4 打包/安装/升级/卸载（本轮未构建）。
- UI-1/UI-4 自动 HVA 与所有者签收（本机 BLOCKED_ENVIRONMENT；CI 该 SHA 为 success）。

**尚未实现**

- PRIV-5 其余明文资产（Goal / transcript / facts / KB / FTS / 凭据）的长期加密方案：DESIGNED_ONLY，需 ADR。
- INT-7 / IV-4 纵向连续性、练习迁移效果：DESIGNED_ONLY。

**已复现未修复（本轮刻意不做，理由在证据报告里）**

- PRIV-6 `LOCAL_DATA_COPY` 说「简历文本仍明文」而代码已 DPAPI 加密（改文案会动 Linux 视觉基线，本机无法取证）。
- POL-2 未知 AI 策略值回落 `AI_ALLOWED`（附另外 10 条策略审计发现，见隐私策略审计 §6）。

**外部阻塞 / 人工阻塞**

- BLOCKED_EXTERNAL：INT-6（provider key）、REL-5（代码签名证书）。
- BLOCKED_ACCOUNT：EXT-3。
- BLOCKED_PLATFORM：PRIV-7（macOS 静态加密）。
- BLOCKED_HUMAN：CV-5 真实 pilot、UI-4 所有者签收，以及全部「真实用户证据」。

**有意保留的非目标**

- 不新增功能、不改视觉主题、不重写智能核心、不为了让 CI 变绿而改测试/断言/阈值/截图。

---

## C. Test Evidence（本轮真实执行）

| 套件 | 命令 | 结果 | SHA |
| --- | --- | --- | --- |
| Backend lint | `ruff check .` | All checks passed（ruff 0.16.9） | `f2d626c` |
| Backend syntax | `python -m py_compile main.py api/assist/pipeline.py api/common/router.py services/privacy/*.py` | exit 0 | `f2d626c` |
| Backend full | `pytest -q --tb=short` | **1523 passed / 3 failed / 4 skipped**，394.56s | `f2d626c` |
| Backend privacy | `pytest tests/test_privacy_exposure.py tests/test_at_rest.py -q` | **45 passed**，8.35s | `f2d626c` |
| Strict route eval | `evals.runners.route_runner` | exact **1.0** / semantic **1.0** / seven-turn **1.0** / unsupported **1.0** | `f2d626c` |
| R2 mandatory eval | `python -m evals.r2_eval --check` | exit 0；heldout 0.8333；mandatory 全过；model_eval BLOCKED-EXTERNAL | `f2d626c` |
| Frontend types | `tsc -b --noEmit` | exit 0 | `f2d626c` |
| Frontend unit | `vitest run` | **431 passed / 60 files**，80.69s | `f2d626c` |
| Frontend build | `vite build` | success，22.91s | `f2d626c` |
| Bundle budget | `ui-v2-bundle-budget.mjs` | `Bundle budget ok`（eager 292.4 kB gz） | `f2d626c` |
| Playwright functional | `playwright test --grep-invert "@visual"` | **67 passed / 3 skipped**，1.8m | `f2d626c` |
| Desktop unit | `node --test *.test.js` | **39 passed** | `f2d626c` |
| Version gate | `check_release_version.py` | exit 0（2.0.0-beta.10 / PRERELEASE） | `f2d626c` |
| License gate | `generate_third_party_notices.py --check` | exit 0 | `f2d626c` |
| **HVA** | `npm run hva` | **未运行**（本机 Chromium headless shell 缺失，重装未完成） | — |
| **Visual regression** | `playwright test --grep @visual` | **未运行**（仓库无 win32 基线，只有 linux/darwin 38 张） | — |
| **真实后端 smoke** | `scripts/e2e_test.py` | **未运行** | — |
| **Packaged smoke / sidecar build** | `scripts/build_sidecar.py` / `packaged_smoke.py` | **未运行** | — |
| **Windows 安装/升级/卸载** | — | **未运行** | — |
| npm audit | — | **未运行**（未改依赖） | — |
| Secret scan | — | **未运行**（无新增凭据，但未跑扫描器） | — |

**3 个 backend 失败的归因**（不掩盖、不删除）：
`test_v2_runtime_provenance` ×2 与 `test_v2_stable_python_environment_replay` ×1，
均为 `RuntimeError: runtime fingerprint input set is empty`，
根因是本会话 Python 子进程无 `TMP/TEMP` 导致 `tempfile` 回落到仓库目录，
使 `git -C <tmp> ls-files` 成功但为空。分类 **ENVIRONMENT_BLOCKER**；
同一 SHA 的 Linux CI `backend` job 为 success。详见 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §1.3。

Evidence paths：`reports/CHENGZHU_V2_RUNTIME_ACCEPTANCE.md`（全部命令与原始输出）、
`reports/CHENGZHU_V2_INTELLIGENCE_QUALITY_REPORT.md`（评测数值与偏差用例）。

### C.2 本分支 PR 的 CI 现状（真实，未通过）

PR #164 的 CI（run `47380259159`）**失败**：`backend`、`hva`、`e2e-visual`、`e2e-playwright`、
`ci-gate` 红；`frontend`、`desktop`、`dependency-security` 绿；`e2e-smoke`、`packaged-smoke` 跳过。

失败发生在**任何仓库代码被执行之前**：

- 三个浏览器 job 死在 `playwright install`：`Playwright does not support chromium on ubuntu26.04-x64`
  （基线通绿时 `ubuntu-latest` 是 24.04，本次已是 26.04）；
- `backend` 死在 pytest 收集期：`sounddevice.PortAudioError: … PulseAudio_Initialize: Can't connect to server`
  （`services.audio` 在 import 期初始化 PortAudio，镜像变更后无音频服务器）。

因此本分支新增的测试在 CI 上**没有被执行**，不是失败。归因 **ENVIRONMENT_BLOCKER（runner 镜像漂移）**，
与 diff 无关（diff 不含 CI 配置、音频代码或 UI 结构）。本轮**没有**修改 `.github/workflows/*`，
因为恢复方式有两种（固定 `ubuntu-24.04`，或升级 Playwright + 补音频 host API），属发布基础设施决策。
详见 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §9。

---

## D. Product Evidence

| 项目 | 证据 | 结论 |
| --- | --- | --- |
| Interview Goal Loop | 浏览器 e2e（`v13-product-loop`、`job-*`、`resume-linkage`、`critical-paths`）通过 | 回路接线已验证；真实面试会话未验证 |
| Conversation Space Loop | 浏览器 e2e（`v20-conversation-profile`）通过 | 同上 |
| Fact provenance | `unsupported_claim_rate = 1.0`；`semantics.py` 的 BLOCK_ASSERTION | 自动化方向正确；真实 LLM 未测 |
| Fast Cue | e2e `SILENT polling never revives an older shown Guidance card` | 状态机正确；真实延迟未测 |
| Deep Answer | `answer_worker` 的 policy 前置拦截（代码审阅） | 未在真实 provider 上跑 |
| Silence | e2e `user speaking produces SILENT` | 自动化已验证；「有用沉默」质量未评估 |
| Reflection / Continue | e2e `Continue collects explicit local pilot self-report without claiming real-user validation` | 写回路径已验证；真实纵向价值未验证 |
| Connector | 六类 provider 的 fail-closed / 二次执行 / 未知结果不可重试（e2e，mock） | 真实账号未验证 |
| **Real human pilot** | 无 | **0 名真实用户、0 个真实会话、0 份人工标签** |

**这一栏必须被读成：没有任何真实用户证据。** 本轮所有「通过」都是自动化或 mock 层面的。

---

## E. Artifacts

本轮**没有**产生安装包、portable 或 BUILD_PROVENANCE。不伪造路径。

| 期望产物 | 状态 | 路径 / SHA256 |
| --- | --- | --- |
| Installer | 未生成 | — |
| Portable | 未生成 | — |
| Build provenance | 未生成 | — |
| SHA256SUMS | 未生成 | — |
| Release notes（新版本） | 未生成（版本未变，沿用 `docs/RELEASE_NOTES_v2.0.0-beta.10.md`） | — |
| Runtime acceptance evidence | 已生成（文本） | `reports/CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` |
| HVA contact sheet | 未生成 | —（`npm run hva:sheet` 未运行） |
| Design closure matrix | 已生成 | `reports/CHENGZHU_V2_DESIGN_RUNTIME_GAP_AUDIT.md` |
| Final reality report | 本文件 | `reports/CHENGZHU_V2_FINAL_REALITY_REPORT.md` |

源码 SHA 与上述文本证据的对应关系：全部证据在本分支 head 上产生，
其前置代码提交为 `f2d626cb1e361c8899ba36391d5d29962b02cfc2`。

---

## F. Final Status

```
DESIGN_CONVERGENCE              = PARTIAL（30 项矩阵已建立；10 项仍未开箱，含 B4/纵向连续性）
PRIVACY_CLOSURE                 = PARTIAL（P0-B1/B2/B3 已修复并验证；B4 明文资产与文案漂移未关闭）
POLICY_CLOSURE                  = OPEN_FINDINGS（11 条已定位，未修复，理由已记录）
INTELLIGENCE_QUALITY            = PARTIAL（严格路由 1.0；heldout 0.8333 有 4 例同向偏差；真实模型未测）
INTERVIEW_RUNTIME               = AUTOMATED_VERIFIED（浏览器回路；真实面试未验证）
CONVERSATION_RUNTIME            = AUTOMATED_VERIFIED（浏览器回路；真实会话未验证）
AUTOMATED_HVA                   = BLOCKED_ENVIRONMENT（本机无法运行；基线 SHA 的 CI 为 success，
                                  但本分支 PR 的 CI 因 runner 镜像漂移而红，见 §C.2）
OWNER_HVA                       = BLOCKED_HUMAN（未签收，未代签）
WINDOWS_RUNTIME                 = PARTIAL（后端/前端/桌面单测与 e2e 在 Windows 上真实跑过；
                                  真实音频链路、睡眠唤醒、长会话 soak 未跑）
PACKAGED_RUNTIME                = NOT_VERIFIED（本轮未构建，也未运行任何安装包）
EXTERNAL_CONNECTOR_EVIDENCE     = MOCK_ONLY（真实账号 replay 未做）
REAL_INTERVIEW_EVIDENCE         = NONE
REAL_CONVERSATION_PILOT         = NONE（0 cohort）
PRODUCTION_CANDIDATE_READY      = FALSE
PRODUCT_EVIDENCE_READY_FOR_STABLE_RELEASE_REVIEW = FALSE
PUBLIC_PRERELEASE_PUBLISHED     = NO（仍为 beta.10，本轮零发布动作）
V2_STABLE_RELEASE               = NO（stable 仍为 v1.4.2）
PMF_PROVEN                      = NO
```

每一项的证据位置：

- `DESIGN_CONVERGENCE` → `CHENGZHU_V2_DESIGN_RUNTIME_GAP_AUDIT.md`（30 行矩阵 + 汇总块）
- `PRIVACY_CLOSURE` → `CHENGZHU_V2_PRIVACY_POLICY_AUDIT.md` §1–§5、§9
- `POLICY_CLOSURE` → 同上 §6（每条带 file:line）
- `INTELLIGENCE_QUALITY` → `CHENGZHU_V2_INTELLIGENCE_QUALITY_REPORT.md` §2–§3
- `INTERVIEW_RUNTIME` / `CONVERSATION_RUNTIME` / `WINDOWS_RUNTIME` → `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §2.5、§3
- `AUTOMATED_HVA` / `OWNER_HVA` → 同上 §7、§9；基线 CI 证据：run `40091037886` 的 `hva` job = success
- `PACKAGED_RUNTIME` / 工件 → 本文件 §E
- `REAL_*` → 本文件 §D 末行（0/0/0）

---

## G. 阻塞清单（不影响本轮已完成的工程结论）

| 阻塞 | 类型 | 解锁条件 |
| --- | --- | --- |
| 真实 provider 质量/延迟 | BLOCKED_EXTERNAL | 提供 `CHENGZHU_EVAL_API_KEY` |
| 真实账号 connector replay | BLOCKED_ACCOUNT | 用户授权的测试账号 + OAuth 审核 |
| 代码签名 | BLOCKED_EXTERNAL | 真实代码签名证书 |
| macOS 支持声明 | BLOCKED_PLATFORM | macOS 构建机 + 可信密码学依赖 + 测试能力 |
| 本机 HVA / 视觉回归 | BLOCKED_ENVIRONMENT | 补回 `chrome-headless-shell.exe`（或被 AV 剥离的 Playwright 二进制）；或改在 Linux 跑 |
| 真实 pilot（5 用户 / 20 会话 / 3 跨会话 Space） | BLOCKED_HUMAN | 真实参与者 + 授权 + 独立人工评审 |
| 所有者 HVA 签收 | BLOCKED_HUMAN | 产品所有者看图签署 |
| 策略 C1–C8 修复 | 决策依赖 | 产品所有者确认「未知策略」与 `AI_LIMITED` 的目标语义 |
| `git fetch/push`（https helper 缺失） | BLOCKED_ENVIRONMENT | 修复本机 git 安装的 `git-remote-https`；本轮改用 GitHub REST API 推送分支 |

---

## H. 下一轮的最短路径（建议）

1. **策略输入边界**：C1（未知值→保守）+ C3（`/pack/freeze` 校验 `ai_policy`）+ 回归测试。
2. **打包链路**：`build_sidecar.py` → installer → fresh install / upgrade from v1.4.2 与 beta.10 → uninstall，
   产出 SHA256 + BUILD_PROVENANCE，并在**非发布模式**下完成（不动版本号）。
3. **真实 pilot 工具链**：用 `v2_conversation_pilot_workspace.py inspect` 确认真实 cohort 是否已存在，
   再决定 `init`；人工签署项保持由人完成。
4. **文案与视觉的一次性同步**：把 `LOCAL_DATA_COPY` 改准，并在 Linux 上重生成**相关**截图
   （只更新受影响的那几张，不做全量覆盖）。

本轮到此为止：可执行的工程部分已完成并取证；需要人或外部授权的部分，明确未完成。
