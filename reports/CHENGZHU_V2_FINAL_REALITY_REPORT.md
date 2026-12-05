# Chengzhu V2 — Final Reality Report（Production Candidate Convergence）

本文件是本轮的唯一结论页。其余报告是证据；若冲突，以本文件与本轮真实命令输出为准。

---

## A. Repository Truth

| 项目 | 值 |
| --- | --- |
| Initial HEAD（本轮起点） | `1700342684666ff189c7066b5575ca9bdf208384`（= `origin/main`，`gh api` 复核） |
| Working branch | `feat/chengzhu-v2-production-candidate-convergence` |
| 本地提交（1–5） | `f2d626c` 隐私 P0 → `f971d56` 现实报告 → `3650da4` SHA 映射 → `62a0639` CI 记录 → `f7618ee` 策略闭包 → `9137595` 依赖钉死 → `135d3c0` 测试跨平台 |
| 远端 head（本轮结束时） | 见 PR #164 的 head；每次推送都用 `tree` 相等校验（`local tree == remote tree`） |
| `origin/main` | 未变动：`1700342684666ff189c7066b5575ca9bdf208384` |
| Public stable | `v1.4.2`（未变动） |
| Public beta | `v2.0.0-beta.10`（tag `a6a6733` 未移动，资产未替换） |
| Release candidate identity | **无**：本轮零版本变更，未产生发布候选 |
| PR | **#164（Draft，base main，未请求合并）** |
| CI（PR head） | 见 §C.1：**三轮，最后一轮 10/10 job success** |

### A.1 推送方式的真相

本机 git 缺 `git-remote-https`（`git fetch` / `git push` 均失败），因此分支是用 GitHub REST API
（`blobs → trees → commits → refs`）推送的。两次推送过程中出现过两个真实问题，都已修复并写进提交信息：

1. 一次用了**工作区文件的 CRLF 字节**（Windows 工作区是 CRLF、blob 是 LF），导致远端 tree 与本地不一致 →
   改为 `git cat-file blob` 取 blob 字节重推（`fix(push): send the committed bytes…`）。
2. 一次因为给 `git cat-file` 传了错误的 object id，把两份报告推成**空文件** → 立即用 `79b2c4d` 修复，
   并核对了远端文件大小（16705 / 11850 字节）与 tree 相等。

所以：**远端提交 SHA 与本地不同、且远端历史里有一次空文件提交**，但**每个远端 head 的 tree 都与本地 tree 相等**，
内容层面没有偏差。

### A.2 Git 纪律

- 未 `reset --hard`、未删除未提交文件、未覆盖用户代码、未 force push、未移动公开 Tag。
- 用户原工作副本（`E:\AI\面试助手`，`feat/chengzhu-v1.3-goal-centered-experience`，`699fafe`）保持原样。
- 零版本号变更 → 未触发 `publish-current-version-on-green-main`（该工作流本轮全部 `skipped`）。

---

## B. Design Closure（本轮变化）

**本轮修复并验证（新增 5 组）**

1. **隐私 P0-1**：`exposure` 把两张加密列拼成一个 base64 再判定 → 逐字段判定 + 逐字段验证。
2. **隐私 P0-2**：加密失败静默通过 → `PROTECTED/UNSUPPORTED/FAILED/EMPTY` + 失败计数 → 真实 gap。
3. **隐私 P0-3**：未知算成「干净」、BitLocker 查错盘、目录不可读与库不存在混淆 → 独立 `UNKNOWN` 通道。
4. **策略 C1–C8**：未知策略值不再回落最宽松；冻结 Pack 成为自动作答的权威；fail-open → fail-closed；
   Pack 读取失败不再降级放宽；Coach `state` 复检策略；`/coach` 纳入 app token。
5. **依赖钉死**：`fastapi==0.143.3` + `opentelemetry-api==1.45.1` —— 否则**今天全新安装的应用起不来**
   （见 §D）。

**本轮仍未完成**

- PRIV-5：其余明文资产（Goal / transcript / facts / KB / FTS / 凭据）的长期方案 → `DESIGNED_ONLY`；
  **决策记录已写**（[AT_REST_COVERAGE_DECISION.md](/E:/AI/面试助手/.runtime/pc-wt/docs/architecture/AT_REST_COVERAGE_DECISION.md:1)），
  含威胁模型、A/B/C/D 方案对比、迁移与回滚规则，以及必须由所有者回答的 4 个问题。
- INT-7 / IV-4：纵向连续性、练习迁移效果 → `DESIGNED_ONLY`。
- C9/C10/C11：屏幕上下文策略读 cfg、`/assist/*` 无策略前置、两套屏幕词表不一致 → **保留**（保守方向或需迁移设计）。
- 真实用户证据：0。

**有意保留的非目标**：不新增功能、不改视觉主题、不重写智能核心、不为变绿而放宽测试。

---

## C. Test Evidence（本轮真实执行）

### C.1 CI（PR head，三轮）

| 轮 | run | 结果 |
| --- | --- | --- |
| 1 | `47380259159` | failure：Playwright 不支持 `ubuntu26.04-x64`；backend 死在 pytest 收集期（PortAudio 无音频服务器）—— **环境漂移，diff 无关** |
| 2 | `47391691707` | 固定 runner 后：`frontend`/`desktop`/`dependency-security`/`hva`/`e2e-visual`/`e2e-playwright` 绿；`backend` 红（2 个新测试写成 Windows 断言 —— 我的测试缺陷） |
| 3 | `47395043919` | **10/10 success**：backend、frontend、desktop、hva、e2e-visual、e2e-playwright、e2e-smoke、packaged-smoke、dependency-security、ci-gate |
| 4 | `47476099937` | `hva` 单点 flake（`onboarding-goal`），`ci-gate` 连带红；`--failed` 重跑后 **全绿**（见 Runtime Acceptance §7 对 flake 的说明） |

### C.2 本机（Windows）

| 套件 | 命令 | 结果 |
| --- | --- | --- |
| Backend 全量 | `pytest -q --tb=short` | **1532 passed / 3 failed / 4 skipped**（400s）；3 个失败 = 已知 tempfile-落在仓库内的 provenance 用例（环境） |
| 隐私专项 | `pytest tests/test_privacy_exposure.py tests/test_at_rest.py` | **55 passed** |
| 策略/教练专项 | `pytest tests/test_intelligence_policy.py tests/test_r2_coach.py …` | **17 + 13 passed**（含 10 个新增） |
| Ruff | `ruff check .` | All checks passed |
| 严格路由 eval | `evals.runners.route_runner` | exact **1.0** / seven-turn **1.0** / unsupported **1.0** |
| R2 eval | `python -m evals.r2_eval --check` | exit 0（heldout 0.8333，4 例同向偏差；model_eval `BLOCKED-EXTERNAL`） |
| Frontend 类型 | `tsc -b --noEmit` | exit 0 |
| Frontend 单测 | `vitest run` | **431 passed / 60 files**（src/lib 73 passed） |
| Frontend 构建 | `vite build` | success；bundle budget ok |
| Playwright 功能 | `--grep-invert @visual` | **67 passed / 3 skipped** |
| Desktop 单测 | `node --test` | **39 passed** |
| 三个 gate | version / notices / bundle | exit 0 |

失败归因写在 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §1.3；没有为变绿而改测试、删断言或放宽阈值。

---

## D. Product Evidence

| 项目 | 证据 | 结论 |
| --- | --- | --- |
| Interview Goal Loop | 浏览器 e2e（`v13-product-loop`、`job-*`、`resume-linkage`、`critical-paths`） | 接线已验证；真实面试未验证 |
| Conversation Space Loop | 浏览器 e2e（`v20-conversation-profile`，含 Prepare→Preflight→Live→Guidance→Continue） | 同上 |
| Fact provenance | `unsupported_claim_rate = 1.0`；`semantics.py` BLOCK_ASSERTION | 自动化方向正确；真实 LLM 未测 |
| Fast Cue / Deep Answer | e2e SILENT 与「不复活旧卡片」；worker 侧策略前置 | 状态机正确；真实延迟未测 |
| Silence | e2e「用户说话产出 SILENT」 | 已验证；「有用沉默」质量未评估 |
| Reflection / Continue | e2e 复查后写回草稿、Review Queue 不擅自指派 | 写回路径已验证；纵向价值未验证 |
| Connector | 六类 provider fail-closed / 二次执行 / 未知结果不可重试（mock） | 真实账号未验证 |
| **Packaged sidecar** | 本机构建 + `packaged_smoke.py` → **passed=true**：fresh run、conversation ask grounded、重启 3.06s、pack/历史/复盘事实持久、schema 13、install dir 未变、license bundled | **打包运行时真实可用（无 Python 假设）** |
| **Real human pilot** | 无 | **0 用户 / 0 会话 / 0 人工标签** |

**本轮发现并修复的最重要产品缺陷**：全新安装当天解析到 fastapi 0.165.1 + opentelemetry 1.46.0，
每个请求都抛 `TypeError: get_logger() takes 1 positional argument…`，应用永远不 ready。
开发 venv（0.143.3 / 1.45.1）一直绿，所以只有**打包 smoke** 能暴露它。已钉死版本并重建验证。

---

## E. Artifacts

本机产出的真实文件（`E:\AI\面试助手\.runtime\pc-wt`）：

| 产物 | 路径 | 说明 |
| --- | --- | --- |
| Backend sidecar | `build\sidecar\chengzhu-backend\chengzhu-backend.exe`（含同目录依赖树） | PyInstaller onedir，`--clean` 构建，provenance 与 pip `--report` 一致 |
| Packaged smoke 报告 | `packaged-smoke.json` → 归档于 `$PI_SCRATCH_DIR\packaged-smoke-pass.json` | `passed: true`，字段见 §D |
| Frontend dist | `frontend\dist`（由 `vite build` 生成） | 打包输入 |
| 首轮失败报告 | `$PI_SCRATCH_DIR\packaged-smoke-first-failure.json` | 保留失败现场（TypeError 全文） |

**Installer / Portable**：CI `Release` 工作流（run `47397780005`，**success**，`--publish never`）已产出：

```
chengzhu-windows-release        502,507,448 B
chengzhu-runtime-ui-evidence     55,796,176 B
```

本机**没有**下载核对：对该 artifact 的下载速率实测约 36 KB/s（10 分钟 21.5 MB / 55.8 MB），
502 MB 需要数小时。因此「能构建」是 CI 实证，「在本机安装/升级/卸载」**未验证**。
文件名与 SHA256 以该 run 的 artifact 为准，本报告不预先写死。
未签名 = 未签名（`signAndEditExecutable: false`，无证书）。


---

## F. Final Status

```
DESIGN_CONVERGENCE              = PARTIAL（30 项矩阵；1 项 PRIV-5 + 2 项纵向仍未实现）
PRIVACY_CLOSURE                 = CLOSED_FOR_KNOWN_P0（B1/B2/B3 修复并验证；B4 明文资产仍 DESIGNED_ONLY）
POLICY_CLOSURE                  = C1–C8 FIXED（自动化验证）；C9–C11 OPEN（保守方向/需迁移设计）
INTELLIGENCE_QUALITY            = PARTIAL（严格路由 1.0；heldout 0.8333 有 4 例同向偏差；真实模型未测）
INTERVIEW_RUNTIME               = AUTOMATED_VERIFIED（浏览器回路；真实面试未验证）
CONVERSATION_RUNTIME            = AUTOMATED_VERIFIED（浏览器回路；真实会话未验证）
AUTOMATED_HVA                   = PASS（CI `hva` job，18 面 × 5 视口，ubuntu-24.04）
OWNER_HVA                       = BLOCKED_HUMAN（未签收，未代签）
VISUAL_REGRESSION               = PASS（CI `e2e-visual`，linux 基线，含改文案后的 Settings）
WINDOWS_RUNTIME                 = PARTIAL（后端/前端/桌面/e2e/打包 sidecar 均在 Windows 上真实跑过；
                                  真实音频链路、睡眠唤醒、长会话 soak 未跑）
PACKAGED_RUNTIME                = VERIFIED 于本机 sidecar + packaged smoke（passed=true）；
                                  installer/portable 由 CI Release run 47397780005 构建成功，
                                  但未在本机安装验证（artifact 下载 36 KB/s，502 MB 需数小时）
EXTERNAL_CONNECTOR_EVIDENCE     = MOCK_ONLY
REAL_INTERVIEW_EVIDENCE         = NONE
REAL_CONVERSATION_PILOT         = NONE（0 cohort）
PRODUCTION_CANDIDATE_READY      = FALSE
PRODUCT_EVIDENCE_READY_FOR_STABLE_RELEASE_REVIEW = FALSE
PUBLIC_PRERELEASE_PUBLISHED     = NO（仍为 beta.10）
V2_STABLE_RELEASE               = NO（stable 仍为 v1.4.2）
PMF_PROVEN                      = NO
```

证据索引：`CHENGZHU_V2_PRODUCTION_CANDIDATE_BASELINE.md`（仓库真相）、
`CHENGZHU_V2_PRIVACY_POLICY_AUDIT.md`（隐私 + 策略逐条）、
`CHENGZHU_V2_INTELLIGENCE_QUALITY_REPORT.md`（评测数值与偏差）、
`CHENGZHU_V2_RUNTIME_ACCEPTANCE.md`（全部命令/输出/CI 三轮/打包）、
`CHENGZHU_V2_DESIGN_RUNTIME_GAP_AUDIT.md`（30 行矩阵）。

---

## G. 阻塞清单与解锁条件

| 阻塞 | 类型 | 解锁条件 |
| --- | --- | --- |
| 真实 provider 质量/延迟 | BLOCKED_EXTERNAL | 提供 `CHENGZHU_EVAL_API_KEY` |
| 真实账号 connector replay | BLOCKED_ACCOUNT | 用户授权的测试账号 + OAuth 审核 |
| 代码签名 | BLOCKED_EXTERNAL | 真实代码签名证书（当前 `signAndEditExecutable:false`，安装包未签名） |
| macOS 支持声明 | BLOCKED_PLATFORM | macOS 构建机 + 可信密码学依赖 + 测试能力 |
| 真实 pilot（5 用户 / 20 会话 / 3 跨会话 Space） | BLOCKED_HUMAN | 真实参与者 + 授权 + 独立人工评审 |
| 所有者 HVA 签收 | BLOCKED_HUMAN | 产品所有者看图签署 |
| 本机 HVA / 视觉回归 / electron-builder | BLOCKED_ENVIRONMENT | 本机二进制被环境剥离（esbuild / chrome-headless-shell / app-builder / git-remote-https）；已改由 CI 覆盖 |
| CI 产物在本机核对 | BLOCKED_ENVIRONMENT | 对 GitHub artifact 的下载速率实测 36 KB/s（`chengzhu-windows-release` 502 MB ≈ 4 小时）；安装/升级/卸载需换网络或由发布流程机器执行 |
| C9/C10/C11 | 决策依赖 | 产品所有者确认「AI_LIMITED 下屏幕上下文与 /assist 启动是否可用」、两套词表迁移方向 |

---

## H. 下一轮最短路径

1. **安装包闭环**：从 CI `Release` artifact 取 installer/portable → fresh install / upgrade from v1.4.2 与 beta.10
   → uninstall → 记录 SHA256 与 BUILD_PROVENANCE（非发布模式，零版本变更）。
2. **真实 pilot 工具链**：`v2_conversation_pilot_workspace.py inspect` 确认是否已有真实 cohort，再决定 `init`；
   人工签署项保持由人完成。
3. **C9/C10 的产品决定**：把「AI_LIMITED 下屏幕上下文是否可用」定下来，然后一次性改闸门 + 测试。
4. **PRIV-5 ADR**：Goal / transcript / facts / KB / FTS 的加密与检索取舍，先出决策记录再实现。

本轮到此为止：工程侧可执行项已全部执行并取证；需要人或外部授权的部分，明确未完成、未代签。
