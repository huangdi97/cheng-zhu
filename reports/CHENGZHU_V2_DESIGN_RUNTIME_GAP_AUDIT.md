# Chengzhu V2 — Design → Runtime Gap Audit（可追踪矩阵）

Baseline: `1700342684666ff189c7066b5575ca9bdf208384`（`origin/main`），Windows 本机。

## 0. 方法与被核验的范围（先说清边界）

- Canonical 基线：`docs/canonical/Chengzhu_v2.0-R1_DESIGN_RUNTIME_CLOSURE_MATRIX.md`（2348 行）。
  本轮**完整阅读了它的状态语义（§0）、当前允许声明块、以及全部 26 个章节标题**，
  但**未逐行审阅全部 2348 行**，也未完成其余 9 份 canonical 文档的通读
  （委派的文档盘点任务 20 分钟未收敛，已终止）。
- 因此本矩阵的状态**不是从文档抄来的**，而是按本轮实测（代码阅读 + 实际命令结果）重新判定；
  「Canonical 锚点」只标注该需求归属的章节，不代表我已校对那一节的每一句。
- 状态词表（指令定义）：
  `DESIGNED_ONLY` / `IMPLEMENTED` / `PARTIALLY_IMPLEMENTED` / `AUTOMATED_VERIFIED` /
  `PACKAGED_VERIFIED` / `REAL_RUNTIME_VERIFIED` / `HUMAN_VERIFIED` / `BLOCKED_EXTERNAL` /
  `BLOCKED_HUMAN` / `REGRESSION` / `NOT_APPLICABLE`。
- 证据前缀说明：`[本机]` = 本轮真实执行过；`[CI]` = 同一 SHA 的 GitHub Actions 结论；
  `[未跑]` = 本轮未执行，不得计入完成。

---

## 1. 隐私 / 同意 / 静态保护

| ID | 需求 | Canonical | 代码入口 | 数据 | 自动化证据 | 本轮状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PRIV-1 | 上传简历原件静态加密（DPAPI） | closure-matrix §10；PRIVACY_AND_POLICY.md | `services/privacy/at_rest.py`、`services/storage/resume_history.add_upload` | `resume_uploads/*` | `test_at_rest.py::test_upload_bytes_are_protected_at_rest`[本机 win32 通过] | AUTOMATED_VERIFIED | 打包运行时未复测 | P1 |
| PRIV-2 | 简历文本列静态加密 | 同上 | `resume_history._seal` | `resume_entries.resume_summary/preview` | `test_resume_text_columns_are_not_plaintext_on_disk`[本机通过] | AUTOMATED_VERIFIED | 同上 | P1 |
| PRIV-3 | 暴露自检逐字段、可区分未知 | closure-matrix §10 | `services/privacy/exposure.py::scan` | 同上 + `*.db` | 本轮新增 30 个测试，`45 passed`[本机] | **AUTOMATED_VERIFIED（本轮修复 P0-B1/B3）** | UI 仍未消费该接口 | P0 |
| PRIV-4 | 加密失败不得伪装成功 | 同上 | `at_rest.protect_outcome` / `failures()` | 进程内计数 | 本轮新增 6 个测试 | **AUTOMATED_VERIFIED（本轮修复 P0-B2）** | 上传响应未回传保护状态 | P1 |
| PRIV-5 | 其余明文资产（Goal/transcript/facts/KB/FTS/凭据）长期方案 | closure-matrix §10、§11 | 未实现 | 各 SQLite | 无 | DESIGNED_ONLY | 需 ADR + 迁移/回滚 + 索引策略 | P1 |
| PRIV-6 | 用户可见文案与代码一致 | PRIVACY_AND_POLICY.md | `frontend/src/lib/privacyCopy.ts` | — | `privacyCopy.test.ts`（断言仍在守旧措辞） | **REGRESSION（已复现未修复）** | 文案说简历文本明文，实际已加密；改文案需重生成 Linux 视觉基线 | P1 |
| PRIV-7 | macOS 静态加密 | closure-matrix §10 | `at_rest.available()` 仅 win32 | — | `test_status_tells_the_truth_about_platform` | BLOCKED_PLATFORM | 无 macOS 环境 | P2 |

## 2. 策略 / 同意

| ID | 需求 | Canonical | 代码入口 | 自动化证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| POL-1 | AI 策略四档在服务端生效（非前端隐藏按钮） | closure-matrix §10；policy 语义注释 | `services/intelligence/policy.py`、`api/assist/answer_worker.py:1119-1129` | 全量 pytest 通过（含既有 policy 测试）[本机] | PARTIALLY_IMPLEMENTED | C4 fail-open；C8 `AI_LIMITED` 未单独执行 | P0 |
| POL-2 | 未知策略值保守处理 | 指令 Phase C | `policy.py:26-29`（回落 AI_ALLOWED） | 无 | **REGRESSION（已复现未修复）** | 见 C1 | P0 |
| POL-3 | 冻结 Pack 为权威，冻结后不因 cfg 变化而放宽 | closure-matrix §3 | `interview_pack.resolve_live_pack`、`policy.py:37-42` | `r2_eval --check` exit 0[本机] | PARTIALLY_IMPLEMENTED | C2/C3/C5 | P0 |
| POL-4 | Human 策略三档 + 会话凭据可撤销 | closure-matrix §10 | `services/coach.py:114-192`、`api/coach/router.py` | e2e `HUMAN_ALLOWED exposes an explicit session-scoped Human Coach link…` 通过[本机] | PARTIALLY_IMPLEMENTED | C6 state 端点不复检策略；C7 `/coach` 未纳入主 app token 中间件 | P1 |
| POL-5 | 屏幕上下文策略与 Pack 一致 | closure-matrix §7 | `api/assist/routes.py:33-43`、`conversation_screen.py` | e2e `MANUAL/AUTO Screen Context …` 通过[本机] | PARTIALLY_IMPLEMENTED | C9/C11 词表与 cfg 读取 | P2 |
| POL-6 | 捕获/记录/外发需参与者授权 | closure-matrix §10 | 同上 + UI 授权流程 | e2e `PRIVATE_OVERLAY verifies Electron protection…` 通过[本机] | IMPLEMENTED | 真人场景未验证 | P2 |

## 3. 智能核心

| ID | 需求 | Canonical | 代码入口 | 自动化证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INT-1 | 严格路由/问题理解（非 alias-lenient） | closure-matrix §6 | `evals/runners/route_runner.py` | exact 1.0 / seven-turn 1.0 / unsupported 1.0[本机] | AUTOMATED_VERIFIED | 真实语料未覆盖 | P1 |
| INT-2 | 行为/经历题 → 经历证据路由 | closure-matrix §6、§15 | 同上 | heldout 0.8333，4 例同向偏差[本机] | **PARTIALLY_IMPLEMENTED** | EXPERIENCE/BEHAVIORAL → KNOWLEDGE 误判 | P1 |
| INT-3 | Fast Cue 不等 Deep Answer；turn 变化取消旧 generation | closure-matrix §7 | `api/assist/answer_worker.py` | e2e `SILENT polling never revives an older shown Guidance card` 通过[本机] | AUTOMATED_VERIFIED | 真实模型未测 | P1 |
| INT-4 | SILENT 是一级决策 | closure-matrix §7 | `ExpressionAction.SILENT`、`conversations.py:2899-2909` | e2e `user speaking produces SILENT` 通过[本机] | AUTOMATED_VERIFIED | 真实用户「有用沉默」未评估 | P0 |
| INT-5 | 来源归属，不把检索结果升级为候选人事实 | closure-matrix §4、§6 | `session_claims.py`、`semantics.py:226-227` | `unsupported_claim_rate = 1.0`[本机] | AUTOMATED_VERIFIED | 真实 LLM 输出未测 | P0 |
| INT-6 | 真实 provider 延迟/质量（p50/p95/p99、TTFUG） | closure-matrix §15 | `scripts/bench_latency.py`、`bench_ttfug.py` | 无 | BLOCKED_EXTERNAL | 无 `CHENGZHU_EVAL_API_KEY` | P1 |
| INT-7 | 纵向连续性（7 天 / 30 会话 / 100 会话） | closure-matrix §5 | — | 无 | DESIGNED_ONLY | 未运行 | P2 |

## 4. Interview 产品回路

| ID | 需求 | Canonical | 代码入口 | 自动化证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IV-1 | Goal → Next Focus → Prepare → Practice → Preflight → Live → Reflection 闭环 | v1.4-R1；closure-matrix §1 | `services/product/*`、`frontend/src/pages` | e2e `v13-product-loop.spec.mjs`、`job-*`、`resume-linkage` 通过[本机]；`v14_validation_evidence.py`[CI] | AUTOMATED_VERIFIED | 真实面试会话未验证 | P1 |
| IV-2 | Preflight blocker-first，后端也拒绝无效启动 | closure-matrix §1 | `services/product/live.py` | e2e critical-paths 通过[本机] | AUTOMATED_VERIFIED | 设备/模型真实状态未测 | P1 |
| IV-3 | Reflection 改变下一场 Prepare，且不污染事实 | v1.4-R1 六问 | `services/product/review.py`、`fix/v1.4-live-reflection-closure` 已合并 | e2e `Continue exposes reviewed local write-back drafts…`（Conversation 侧）通过 | PARTIALLY_IMPLEMENTED | Interview 侧真实纵向证据缺失 | P1 |
| IV-4 | Practice 可迁移到后续表现 | v1.4-R1 | 同上 | 无 | DESIGNED_ONLY | 需要真人前后对比 | P2 |

## 5. Conversation 产品回路

| ID | 需求 | Canonical | 代码入口 | 自动化证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CV-1 | Home → Space → Prepare → Preflight → Frozen Pack → Live → Continue → Write-back | closure-matrix §1、§3、§12 | `services/product/conversations.py` | e2e `Prepare → Preflight → Live → Guidance → Continue is one real product loop` 通过[本机] | AUTOMATED_VERIFIED | 真实会话未验证 | P0 |
| CV-2 | Conversation 对象生命周期（Decision/Commitment/Task/Open Thread…） | closure-matrix §2、§5、§12 | `conversations.py` | e2e `Decision supersession is explicit…`、`Review Queue never silently assigns…` 通过[本机] | AUTOMATED_VERIFIED | 保留/导出/tombstone 未经真人核验 | P2 |
| CV-3 | Guidance Arbiter 车道（Recall/Talking Point/…/SILENT） | closure-matrix §7 | `conversations.py`、`conversation_screen.py` | e2e `Live exposes explicit Talking Point and Delivery planner lanes` 通过[本机] | AUTOMATED_VERIFIED | 真实会议质量未评估 | P2 |
| CV-4 | 未经确认不写入长程事实；未经第二步授权不外发 | closure-matrix §12 | 同上 + 连接器执行闸门 | e2e `approved draft requires Execution Request then a second explicit Execute before SUCCEEDED` 通过[本机] | AUTOMATED_VERIFIED | 真实外部系统未执行 | P0 |
| CV-5 | 真实 5 用户 × 20 会话 × 3 跨会话 Space | STABLE_PROMOTION_GATE；pilot workspace v7 | `scripts/v2_conversation_pilot_workspace.py` | 无 | BLOCKED_HUMAN | 无真实 cohort、无真人签署 | P0 |

## 6. 外部连接器

| ID | 需求 | Canonical | 代码入口 | 自动化证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EXT-1 | 六类 provider 具备契约与 fail-closed | CONNECTOR_CAPABILITY_CONTRACT | `services/connectors/*`（e2e 覆盖 UI 路径） | e2e `External Context stays fail-closed when catalog exists but no real adapter/account exists` 通过[本机] | AUTOMATED_VERIFIED（mock） | 真实账号/scope/撤销未验证 | P1 |
| EXT-2 | 幂等 + 未知结果不可重试 | 同上 | 执行记录表 | e2e `ambiguous external outcome is visible and cannot be retried from Continue` 通过[本机] | AUTOMATED_VERIFIED（mock） | 真实远端超时未验证 | P1 |
| EXT-3 | 真实账号 replay（CODE/AUTH/SCOPES/READ_SYNC/WRITE_EXECUTION/REVOCATION） | 同上 | `scripts/v2_local_github_replay.py` | 无 | BLOCKED_ACCOUNT | 无授权测试账号 | P1 |

## 7. UI / 视觉

| ID | 需求 | Canonical | 证据 | 状态 | 剩余缺口 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| UI-1 | UI V2 视觉冻结 R2 的面板与层级 | `docs/product/CHENGZHU_UI_V2_VISUAL_FREEZE_R2.md` | HVA 脚本存在；本轮**未能运行**（见下） | BLOCKED_ENVIRONMENT（`[CI]` 该 SHA 为 success） | 本机 Playwright 缓存缺 `chrome-headless-shell.exe`，重装未完成 | P1 |
| UI-2 | 视觉回归（像素基线） | 同上 | `frontend/e2e/__screenshots__/visual.spec.mjs/` 共 38 张，**只有 `-linux`/`-darwin`** | NOT_APPLICABLE（本机无法比对） | 需 Linux 环境或 `update-visual-snapshots` 工作流 | P2 |
| UI-3 | 无障碍 / a11y | 同上 | `e2e/a11y.spec.mjs` | AUTOMATED_VERIFIED（含在 67 passed 内） | 真人键盘走查未做 | P2 |
| UI-4 | 所有者 HVA 签收 | 同上 | `npm run hva:sheet` | BLOCKED_HUMAN | 需产品所有者看图签收 | P0 |

## 8. 发布 / 证据

| ID | 需求 | 证据 | 状态 | 剩余缺口 |
| --- | --- | --- | --- | --- |
| REL-1 | 版本一致性 | `scripts/check_release_version.py`[本机 exit 0] | AUTOMATED_VERIFIED | — |
| REL-2 | License / 第三方声明 | `scripts/generate_third_party_notices.py --check`[本机 exit 0] | AUTOMATED_VERIFIED | — |
| REL-3 | 运行时指纹 / provenance | `scripts/runtime_fingerprint.py` | PARTIALLY_IMPLEMENTED | 本机 3 个测试因 tmp 目录落在仓库内而失败（环境）；Linux CI 通过 |
| REL-4 | Windows sidecar / Electron / Installer / Portable 的真实构建 | `scripts/build_sidecar.py`、`packaging/*` | NOT_RUN | 本轮未构建；不得声称 RC 可用 |
| REL-5 | 代码签名现状 | — | BLOCKED_EXTERNAL | 无签名证书；不得声称已签名 |
| REL-6 | 不触发自动公开发布 | `publish-current-version-on-green-main.yml` | AUTOMATED（本轮零版本变更） | 发布仍需独立授权 |

---

## 9. 汇总（按本轮证据）

```
DESIGNED_ONLY             : PRIV-5, INT-7, IV-4
IMPLEMENTED               : POL-6
PARTIALLY_IMPLEMENTED     : POL-1, POL-3, POL-4, POL-5, INT-2, IV-3, REL-3
AUTOMATED_VERIFIED        : PRIV-1, PRIV-2, PRIV-3(本轮修复), PRIV-4(本轮修复),
                            INT-1, INT-3, INT-4, INT-5,
                            IV-1, IV-2, CV-1, CV-2, CV-3, CV-4,
                            EXT-1, EXT-2, UI-3, REL-1, REL-2, REL-6
REGRESSION（已复现未修复）: PRIV-6, POL-2
PACKAGED_VERIFIED         : 无（本轮未构建安装包）
REAL_RUNTIME_VERIFIED     : 无（本轮未在打包运行时里跑真实数据）
HUMAN_VERIFIED            : 无（所有人工签署项均未执行，也未代签）
BLOCKED_EXTERNAL          : INT-6, REL-5
BLOCKED_ACCOUNT           : EXT-3
BLOCKED_HUMAN             : CV-5, UI-4
BLOCKED_PLATFORM          : PRIV-7（macOS）
BLOCKED_ENVIRONMENT       : UI-1（本机 Playwright 缓存）
NOT_APPLICABLE            : UI-2（本机无对应平台基线）
```

**不要把这个列表读成完成度百分比。** 分母不是固定的：`REAL_RUNTIME_VERIFIED` 与
`HUMAN_VERIFIED` 的样本量（真实会话数、真实用户数、真实评审人数）在本轮均为 0。
