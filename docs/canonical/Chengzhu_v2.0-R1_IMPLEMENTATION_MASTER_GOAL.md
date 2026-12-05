# 成竹 Chengzhu v2.0-R1
## Personal Conversation Intelligence｜Implementation & Rollout Master Goal
**日期**：2026-10-06  
**状态**：CANONICAL IMPLEMENTATION GOAL  
**v2.0 设计/runtime closure**：PR #19 已合并  
**当前 productization 分支**：`feat/chengzhu-v21-conversation-final-closure`  
**当前 packaged-runtime gate PR**：#27  
**最高设计依据**：`Chengzhu_v2.0-R1_PERSONAL_CONVERSATION_INTELLIGENCE.md`

> PR #18 / #19 继续作为历史 provenance：#18 建立 Conversation runtime，#19 完成第一轮 design/runtime closure；它们不再代表当前工作分支或当前完成状态。

---

# 0. 总目标

把 Chengzhu 从已发布的 Interview-first 产品，扩展成一个仍以个人为中心的：

> **Personal Conversation Intelligence**

并做到：

```text
不是：
meeting recorder
meeting summary app
generic chatbot in a meeting
sales-only coach
team workspace clone

而是：
用户自己的长期事实 / 项目 / 关系 / 决策 / 承诺 / 目标
        ↓
冻结进每一场允许使用的 Session Pack
        ↓
结合当前话题 / 明确 stakeholder / policy
        ↓
判断“现在是否值得说、说什么、对谁说、是否应该沉默”
        ↓
会后把真实变化带到下一场
```

---

# 1. 状态模型：永远不要再混淆这四层

## 1.1 DESIGN_COMPLETE
产品、对象、交互、AI、privacy、eval、rollout 已定义。

## 1.2 RUNTIME_AVAILABLE
仓库里存在真实 route / UI / API / persistence / test 路径，可以运行。

## 1.3 BETA_PRERELEASE
经过 packaged runtime evidence、installer / portable、download-back 与 release provenance gate，以 GitHub Prerelease 公开，可供真实 dogfood；不得成为 Stable Latest。

## 1.4 PRODUCTIZED_RELEASE
经过稳定版 packaged release、runtime evidence、download-back、release provenance gate，对公众作为 stable 产品发布。

## 1.5 REAL_USER_VALIDATED
真实用户在真实对话中证明：
- Recall 有用；
- Opportunity precision 足够高；
- 不必要打断足够少；
- continuity 真正减少认知负担；
- 不只是 synthetic / mock / dogfood。

当前禁止把这四层互相替代。

---

# 2. 当前真实基线

## 2.1 Interview Profile

```text
DESIGN_COMPLETE = TRUE
RUNTIME_AVAILABLE = TRUE
PRODUCTIZED_RELEASE = TRUE
REAL_USER_VALIDATED = FALSE
```

Interview v1.4.x 已有正式 Windows packaged release 与 release provenance evidence，但没有真实用户价值/PMF 结论。

## 2.2 Conversation Profile

Conversation runtime 已经由历史 PR #18 建立，并在后续 main 持续扩展：

- opt-in Conversation Beta；
- Profile Switcher；
- Conversation Home；
- Spaces；
- Prepare；
- Preflight；
- Live；
- Continue；
- Decisions；
- History；
- Project Sync / Design Review / Presentation-QA / 1:1 / Client Call / Negotiation 模板；
- source-aware Manual Ask；
- cross-session Recall；
- Contribution Opportunity；
- deterministic SILENT / suppression；
- Conversation-owned TRANSCRIPT capture；
- opt-in local scheduled Conversation reminder（desktop only，privacy-safe，非 Calendar discovery）；
- additive persistence；
- export / retention / delete provenance；
- local DraftActions；
- synthetic/runtime/E2E gates。

历史 PR #19 已完成第一轮 canonical/runtime closure。其后 main 又继续完成 packaged Beta、Profile Playbooks、auditable Expression Plan、AUTO Screen Context、desktop Share Privacy、Conversation Human Coach、connector capability registry、stable promotion evidence evaluator 与 privacy-safe local reminders。

当前仓库状态：

```text
V2_DESIGN_COMPLETE = TRUE
V2_CONTRACT_COMPLETE = TRUE
V2_RUNTIME_AVAILABLE = TRUE
V2_BETA_PACKAGED_ENGINEERING_EVIDENCE = TRUE
V2_BETA_PRERELEASE_CANDIDATE = TRUE
V2_PRODUCTIZED_RELEASE = FALSE
REAL_CONVERSATION_USER_EVIDENCE_PENDING = TRUE
PMF_PROVEN = FALSE
```

---

# 3. 产品楔子与模板等级

## 3.1 Launch wedge

优先验证：

1. Project Sync；
2. Design Review。

原因：
- 用户自己的历史事实 / decision / commitment continuity 价值最容易观察；
- provenance 与 owner / due / supersession 有明确语义；
- 比销售 coaching 更少依赖组织 CRM；
- 比 1:1 / negotiation 更少触碰隐藏心理推断；
- 更适合内部 dogfood。

## 3.2 Shared-runtime templates

以下模板允许使用同一 Conversation runtime：

- Presentation / Q&A；
- 1:1；
- Client Call；
- Negotiation。

但：

```text
runtime available
!=
profile-specific behavior validated
!=
stable productized release
```

每个模板只有在专属 E2E / policy / real-session evaluation 完成后，才能提高状态等级。


## 3.3 Profile Playbook Gate

所有 Profile 在 shared runtime 之上必须拥有真实、冻结、可测试的 Playbook，而不是只修改 label / default mode / Guidance allowlist。

每个 Playbook 至少定义：

- success conditions；
- priority truth types；
- Prepare prompts；
- closing objective；
- boundaries。

必须贯穿：

```text
Template Picker
→ Prepare
→ Frozen Session Pack
→ Live Session Pulse
→ Continue Reviewed Outcome Evidence
```

Continue 只统计 review 后的 priority truth outputs；禁止生成：

- meeting quality score；
- success percentage；
- pseudo-readiness；
- 未经真实会话证据支持的“该模板已验证”。

`runtime specialization exists != specialized behavior validated`。

---

## 3.3 Profile Playbook Gate

所有 Profile 在 shared runtime 之上必须拥有真实、冻结、可测试的 Playbook，而不是只修改 label / default mode / Guidance allowlist。

每个 Playbook 至少定义：

- success conditions；
- priority truth types；
- Prepare prompts；
- closing objective；
- boundaries。

必须贯穿：

```text
Template Picker
→ Prepare
→ Frozen Session Pack
→ Live Session Pulse
→ Continue Reviewed Outcome Evidence
```

Continue 只统计 review 后的 priority truth outputs；禁止生成：

- meeting quality score；
- success percentage；
- pseudo-readiness；
- 未经真实会话证据支持的“该模板已验证”。

`runtime specialization exists != specialized behavior validated`。


# 4. 必须存在的用户主循环

```text
Conversation Home
→ Space
→ Next Focus
→ Prepare
→ Preflight
→ Frozen Session Pack
→ Participate
→ Continue
→ Next Focus
→ same Space
```

任何新增页面必须服务这条 loop，禁止重新退化成：

```text
Transcript
Summary
Meeting list
AI chat
```

几个互相割裂的模块。

---

# 5. 全局 IA Gate

Conversation Profile 激活时一级导航只允许：

```text
首页
对话空间
我的成竹
资料库
历史
设置
```

全局：

```text
[开始]
```

行为：
- 当前位于某个 Space → 进入该 Space Prepare；
- 其他 Conversation 页面 → 创建 Space / Preflight 路径；
- 不允许跳回 Interview Go Live。

禁止增加：
- Project Sync；
- Design Review；
- Client Call；
- Negotiation；
- 1:1

作为独立一级导航。

---

# 6. Conversation Home Gate

第一屏只回答：

- 下一场；
- Next Focus；
- 我欠的；
- Waiting / Open Questions；
- Recent Change。

禁止：
- productivity score；
- influence score；
- sentiment；
- pseudo-readiness；
- 伪精确百分比。

---

# 7. Conversation Space Gate

必须具有：

## Overview
- Next Focus；
- Next Session；
- Open Commitments；
- Open Questions；
- Recent Decisions；
- relevant participants；
- Last Session Delta。

## Prepare
- Session Goal；
- Agenda；
- Brief；
- unresolved items；
- relevant decisions；
- sources；
- Quick Notes；
- expected questions；
- contribution candidates；
- Session Pack Preview。

## Sessions
- 每一场真实 Session；
- Continue；
- source / review 状态；
- 不回退到 Interview History。

## Decisions
- Proposed / Agreed / Superseded；
- provenance；
- speaker / confirmer；
- objection；
- follow-up；
- supersession chain。

---

# 8. Session Pack Gate

开始一场前必须冻结：

- Space identity；
- Goal ids；
- selected Ready sources；
- skipped/unready sources；
- Quick Notes；
- confirmed Conversation Items；
- participants；
- **我的表达 / Expression Profile**；
- Session Policy；
- capture mode；
- processing mode；
- assistance mode；
- consent acknowledgement；
- retention policy；
- **resolved processing runtime / data path**。

Pack 必须有 digest。

原则：

> 后续资料变化、表达偏好变化、全局配置变化不得静默改写已经开始的这一场。

---

# 9. Truth / Provenance Gate

一等实体：

- Decision；
- Commitment；
- Task；
- Deadline；
- Risk；
- Assumption；
- OpenQuestion；
- Proposal；
- Objection；
- Metric；
- Status。

状态：

- PROPOSED；
- AGREED；
- COMMITTED；
- DONE；
- SUPERSEDED；
- UNKNOWN。

审核：

- AI_EXTRACTED；
- USER_CONFIRMED；
- USER_EDITED；
- USER_REJECTED；
- SOURCE_CONFIRMED。

硬规则：

1. transcript segment 只是 source；
2. summary 不能自己成为 truth authority；
3. Decision → AGREED 需要 provenance + 明确 review；
4. Commitment / Task → COMMITTED 需要 owner + provenance + review；
5. Deadline 必须有来源；
6. Superseded 保留旧事实，不做破坏性覆盖；
7. owner / speaker / due / state 可以分别 unknown；
8. Quick Note 不能自动升级成 evidence；
9. 删除已确认事项所属 Session 时保留 provenance tombstone。

---

# 10. Counterparty / Stakeholder Gate

允许长期保存：

- role；
- explicit priority；
- explicit concern；
- stated position；
- decision authority；
- relationship context；
- source；
- confidence。

UI 明确分：

```text
Known / Explicit
Inferred / Temporary
Unknown
```

禁止把：
- emotion；
- personality；
- hidden intent；
- secret bottom line；
- “他不信任你”；
- “他想压价”

当作长期确定事实。

临时 inference：
- session-scoped；
- TTL；
- 不自动进入长期 Memory。

---

Conversation State 同样是派生 read model：phase / topic / user-speaking / audience context / current items / reviewed open threads / last guidance 从已有真值对象组合，不新增独立可写状态表。

# 11. Expression Planner Gate

输入至少覆盖：

- goal；
- current topic；
- explicit audience role；
- explicit concern；
- decision authority；
- relationship context；
- selected evidence；
- shared Expression Profile；
- session policy；
- interruption / suggestion budget。

允许动作：

- SILENT；
- ANSWER；
- RECALL；
- ADD_TALKING_POINT；
- ASK_QUESTION；
- FLAG_RISK；
- CLARIFY；
- SUMMARIZE；
- COMMIT_NEXT_STEP。

底线：

> 修改表达结构，不修改事实。

Runtime closure：

- 每个 Guidance event 在 service boundary 派生 Expression Plan；
- `PRIMARY_CARD` 与 `SILENCE` 使用同一派生 contract；
- Plan 必须携带 provenance、warnings、suppression reasons；
- target participant 只能来自用户明确选择的 frozen participant；
- 清空 participant 选择必须清掉旧 target，禁止跨 turn 串线；
- Expression Plan 不新增数据库 truth，不允许与 Guidance 双写/漂移。

---

Runtime closure：Expression Plan 是 Guidance 的派生展示层，不单独建立第二套持久化 truth。长期审计以 Guidance 的 kind / expression_action / source_refs / reason / user_action 与 frozen Session Pack 为准；DELIVERY 读取共享 Expression Profile 与 explicit audience context 生成结构提示。

# 12. Guidance Arbiter Gate

硬优先级：

```text
Direct Question
> Critical Risk
> High-confidence Recall
> High-value Contribution Opportunity
> Open Question
> Delivery
```

必须实现：

- 一次最多一个 primary Guidance；
- direct question 取消旧 proactive opportunity；
- critical risk 可以抢占普通机会；
- 用户连续说话默认 suppress proactive；
- source visibility 不允许 → 不进入 Guidance；
- 无 provenance 的个人事实 → 不主动提示；
- duplicate / semantic repeat → suppress；
- stale context → suppress / downgrade；
- social risk 高 → SILENT；
- Balanced / Active 有 suggestion budget；
- transcript-driven Recall 也必须服从 visibility + budget；
- Quiet 只允许 direct question / critical risk / manual ask。

---

# 13. Privacy / Consent Gate

Preflight 是产品面，不是免责文字。

必须显示并冻结：

- Capture Mode；
- Processing Mode；
- transcript retention；
- participant consent status（用户报告）；
- participant transparency plan（用户报告）；
- selected sources；
- connector permissions；
- screen context；
- AI Assistance Policy；
- Human Assistance Policy；
- Share Privacy；
- external write-back。

默认：

```text
Local-first
No auto-share
No auto-send
No auto-create external task
No biometric identity
No emotion/sentiment profiling
No hidden-intent claims
No claim that participants were automatically notified
```

## 13.1 Runtime truth

尤其禁止：

```text
UI says LOCAL
but STT can silently use remote provider
```

因此必须解析：

```text
capture locality
STT locality
inference locality
retention locality
write-back locality
```

如果 policy 与真实 runtime path 不一致：
- fail closed；
- 不静默降级；
- 不只显示 warning。

Capture start 必须二次校验，防止 Preflight 后配置改变。

---

# 14. 当前 Runtime 能力与外部边界

本节同时记录已经进入 beta.2 的真实 runtime，以及仍必须保持 unavailable / external-gated 的能力。禁止把“曾经 blocked”当成当前事实，也禁止把 external dependency 用 placeholder 冒充完成。

## Conversation Screen Context
MANUAL 已实现为 Conversation-owned capability：每次由用户主动抓取，原图不落库，保存的只是 observation text + image/model-route provenance；LOCAL processing 下 remote vision fail-closed，冻结 vision fingerprint 在会中变化时拒绝继续抓取。AUTO 仍未接线，不能直接假设 Interview screenshot pipeline 可以安全复用。

## Conversation Human Coach
已形成独立 Conversation runtime，不直接映射 Interview global session：

- `session_kind=conversation`；
- 必须绑定明确 `target_session_id`；
- frozen `HUMAN_ALLOWED` policy + participant transparency plan；
- Live 后显式生成一次性链接，不随 Session 自动连接；
- transcript / AI Guidance / frozen Session Context 逐项授权；
- helper 不读取 Interview Resume/JD；
- Human advice → `HUMAN_COACH` audit，`is_evidence=false`；
- 不进入 Conversation Item / Memory / automatic extraction；
- Session end/delete/Space erase 自动 revoke；
- 无键鼠远控；
- public relay 未配置时继续 BLOCKED-EXTERNAL。

当前允许声明 `RUNTIME_AVAILABLE`；只有 beta.2 exact-SHA Windows Release gate 与 public prerelease 完成后，才允许声明该能力已进入已发布的 packaged Beta。真实会话价值仍需独立用户证据。

## Conversation Private Overlay / Share Privacy
已实现桌面 runtime：Conversation Session Policy 可请求 `PRIVATE_OVERLAY`；Preflight 只声明“Start 时验证”，点击开始前前端通过 Electron bridge 临时启用 `setContentProtection` 并再次读取状态，随后把 runtime proof 交给 backend。proof 缺失/无效时 Start fail-closed。verified state 冻结进 Session Pack，Live 显示保护状态；会话正常结束后恢复开始前的全局 Share Privacy 默认。Web fallback 没有 Electron bridge 时不得开始该 policy。该能力只降低受支持捕获路径中的意外暴露，不是安全、隐身或“不可检测”保证。

## External connectors
当前已经有 concrete opt-in providers，但“代码存在”仍不等于任意真实账号已经连接：

- GitHub：`project.read` + reviewed `issue.create`；2026-10-11 专用私有测试仓库 real-account replay PASS；
- Google Calendar：read-only `calendar.read`；真实 Google account evidence 仍 pending；
- Google Drive / Docs：read-only `docs.read`；真实 Google account evidence 仍 pending；
- Gmail：reviewed `email.send` only，不读取 inbox；真实账号 evidence 与 Google sensitive-scope publication/verification 仍是 external gate；
- Microsoft To Do：reviewed `task.create` only；真实 Microsoft account evidence 仍 pending；
- Local Markdown / Obsidian：reviewed `decision_log.write`，本机 root 只通过 opaque env reference 解析；
- MCP：只有 capability contract，没有 concrete adapter/auth/account runtime。

所有 read permission 必须满足 real adapter + CONNECTED account + exact grant + current health；否则 Preflight fail-closed。Write capability 不能继承为 Session read permission，必须进入独立 reviewed execution flow。

## Actual external write-back
当前真实语义：

```text
Conversation truth
→ local DraftAction
→ explicit review
→ APPROVED
→ exact CONNECTED account + target
→ Execution Request
→ second explicit Execute
→ provider outcome
```

因此：

- `APPROVED` 仍只表示本地审核完成；
- `Execution Request` 仍不等于外部副作用已经发生；
- 只有 provider 明确返回成功，或用户完成 provider-side reconciliation，才允许进入 `SUCCEEDED`；
- timeout / transport exception / missing explicit outcome 必须进入 `UNKNOWN_OUTCOME`，不得自动重试可能已发生的副作用；
- GitHub issue.create 已有真实测试账号 replay；
- Gmail / Microsoft To Do 的真实 success 仍需要各自真实账号 evidence；
- Local Markdown decision_log.write 为本机 reviewed external execution，不代表云端同步。

因为 concrete provider adapter / OAuth credential provisioning 仍是 external gate。

---

# 15. Integration Rollout

## Phase A — Personal local runtime
当前主线。

目标：
- Space continuity；
- local capture；
- provenance；
- Guidance；
- Continue；
- export/delete；
- synthetic/runtime validation。

## Phase B — Read-only connectors

Provider-agnostic runtime 已落地；只有运行时注册了真实 adapter、health=ok、账户已连接且 capability 被用户显式选入 Session Policy 时，Calendar / Docs / Mail / project tracker 才可进入本场。

规则：
- product.db 只保存 non-secret connector metadata，不保存 OAuth token / API key；
- connector 只是 source，不提升 truth authority；
- capability permission 进入 Session Policy；
- read context 在 Session start 时冻结进 Pack，后续外部变化不静默改写本场；
- 没有真实 adapter / capability / health 时 Preflight fail-closed；
- 默认仓库不捆绑或伪造任何 Gmail / Outlook / Calendar / Jira / Linear provider。

## Phase C — Reviewed write-back
支持：
- follow-up draft；
- task draft；
- issue draft；
- decision-log draft。

必须：

```text
Draft
→ explicit user review
→ explicit target
→ explicit execute
→ connector result / failure
→ audit trail
```

Runtime state machine 已落地：
- `APPROVED` 只表示本地草稿审核通过；
- 只有 capability-matched real connector 才出现 execute；
- execution 独立记录 `PENDING / SUCCEEDED / FAILED`；
- 只有 `SUCCEEDED` 可声明 provider 接受了动作；
- 同一 draft + connector + operation 的成功执行幂等；
- provider 失败不会反写 Conversation truth 或把 DraftAction 改成“失败事实”。

## Phase D — Organization
只有个人 v2 真实验证后再设计：
- shared decision registry；
- team commitments；
- org permissions；
- shared policy；
- enterprise governance。

禁止在个人价值未验证前先做团队平台。

---

# 16. Evaluation Gate

## 16.1 本地可观测 proxy

允许计算：
- source attribution coverage；
- guidance adoption rate；
- guidance dismissal rate；
- suppression rate；
- duplicate suppression count；
- review queue size；
- approved draft rate；
- latency；
- recovery；
- deletion/export integrity。

它们只能叫：
> observed runtime proxy

## 16.2 必须真人标注

- Recall Precision；
- Source Attribution Accuracy；
- Direct Question Detection；
- Decision/Commitment State Precision；
- Opportunity Precision；
- Interruption Regret；
- Useful Silence Rate；
- Continue Write-back Accuracy；
- real cross-session value；
- real cognitive load。

禁止：
- 用 adoption 代替 precision；
- 用 synthetic success 代替 real-user value；
- 用 test coverage 代替 PMF。

---

# 17. CI / Release Gate

## PR Gate

必须：
- backend lint；
- backend compile；
- backend tests；
- frontend typecheck/build/tests；
- desktop；
- Playwright；
- visual；
- shared Interview regressions。

任何红项：
- 不写 ENGINEERING_COMPLETE；
- 不更新稳定 release；
- 不绕过已有 gate。

## Conversation Beta Runtime Candidate Gate

PR #27 已把 Conversation 纳入现有 Windows packaged / release 验证链。在该 PR 的 CI + Release Windows job 最终通过前，只允许声明：

```text
PACKAGED_CONVERSATION_GATE_IMPLEMENTED = TRUE
PACKAGED_CONVERSATION_EVIDENCE_PROVEN = PENDING
```

该 gate 复用同一 `scripts/packaged_smoke.py` 与 packaged UI evidence harness，因此会同时覆盖 CI Windows sidecar smoke、Release PR build、clean-install replay、installed-layout smoke、download-back smoke、packaged BrowserWindow evidence，以及 hosted-runner packaged frontend fallback。

必须证明：
- clean source checkout；
- Windows desktop startup；
- Conversation opt-in；
- Home；
- Space；
- Prepare；
- Preflight；
- Live；
- Continue；
- History；
- 390px；
- capture start/pause/resume/stop；
- source-aware Manual Ask；
- SILENT；
- provenance review；
- export/delete；
- privacy fail-closed evidence。

## Public Conversation Beta Prerelease Gate

`v2.0.0-beta.2` 已按以下门禁公开发布；`v2.0.0-beta.3` 必须复用完全相同的 exact-SHA / clean-install / download-back / provenance 门禁，不能因为是后续 Beta 降级：

- exact green main SHA；
- Windows installer + portable；
- Conversation packaged runtime UI evidence；
- independent Conversation screenshot evidence；
- clean installer replay；
- installed-layout smoke；
- SHA256；
- GitHub draft download-back；
- downloaded installer replay；
- tag/source provenance；
- `prerelease=true`；
- `latest=false`；
- GitHub Stable Latest 仍不是该 Beta tag。

截至 beta.3 candidate 合并前，公开 release truth 仍是：

```text
V2_BETA_PRERELEASE_PUBLISHED = TRUE
PUBLISHED_BETA_TAG = v2.0.0-beta.5
PUBLISHED_BETA_SOURCE_SHA = 3c29112b6256d78f26c7d70670b558c6c24d6a3b
NEXT_BETA_CANDIDATE = v2.0.0-beta.6
STABLE_LATEST = v1.4.2
```

beta.5 已于 2026-10-12 从 exact green main SHA `3c29112b6256d78f26c7d70670b558c6c24d6a3b` 公开为 GitHub Prerelease。当前 source 正在准备 `v2.0.0-beta.6` real-pilot operationalization candidate；beta.6 只有在 exact main CI、Windows build/clean-install、draft download-back、downloaded installer replay、tag/source 与 prerelease-channel gate 全部完成后才允许成为 published truth。Main CI #923 与 Release run #316 均 SUCCESS；Release 完成 Windows build/test、clean-install、draft download-back、downloaded asset SHA256、downloaded installer replay、packaged smoke、prerelease channel、Stable Latest 保持、tag/source invariant、post-publish verification regression 与 verification artifact upload。beta.5 继承 beta.4 已发布的 schema v10–v12 Pilot Evidence Bridge / retention / auto-runtime provenance，并进一步打包 scope-aware dependency-security hardening、electron-builder 26.17.0、Vite 6.4.4 与 Stable Promotion Policy v4 authorized-cohort binding。详见 `docs/releases/V2_0_0_BETA_5_PUBLICATION_PROVENANCE.md`。beta.4 / beta.3 继续作为不可变历史发布 provenance 保留。

仍不允许：

```text
V2_PRODUCTIZED_RELEASE = TRUE
REAL_USER_VALIDATED = TRUE
PMF_PROVEN = TRUE
```

## Stable v2 Productized Release Gate

在宣称 `V2_PRODUCTIZED_RELEASE=TRUE` 前还需要：
- PR #27 packaged Conversation evidence 全绿；
- packaged Windows runtime evidence（API + BrowserWindow/fallback UI）；
- clean install replay；
- installer/portable artifacts；
- SHA256；
- download-back verification；
- release provenance；
- README/public screenshot truth；
- no current critical runtime blocker。

---

# 18. Real-user Gate

真实用户不存在时：

允许：
- synthetic dry run；
- deterministic tests；
- local dogfood；
- mock E2E；
- packaged runtime evidence。

不允许：
- “用户喜欢”；
- “降低 30% 认知负担”；
- “提升会议质量”；
- “Opportunity precision 已验证”；
- “PMF 成立”。

第一批真实用户建议只验证 Project Sync / Design Review。

最低需要采集：
- 每条 shown Guidance 是否 useful；
- 每条 dismissed / ignored 的原因；
- 哪些本应提示但没提示；
- 哪些提示打断了表达；
- Recall 是否准确；
- source 是否正确；
- 会后 Continue 是否减少下一次准备时间；
- 用户是否愿意连续使用同一个 Space。

---

# 19. 当前完成定义

逐项设计→runtime 对照与证据索引见：

- [v2.0-R1 Design → Runtime Closure Matrix](Chengzhu_v2.0-R1_DESIGN_RUNTIME_CLOSURE_MATRIX.md)


本次 v2.0-R1 closure 只有在以下条件同时成立时才算“设计与当前仓库可做部分做完”：

- canonical 已同步真实实现；
- competitive research 有当前外部证据；
- implementation master goal 存在；
- executable contract 不再说 runtime 不存在；
- Profile 的 `productized` 与 `runtime_available` 分开；
- Room / Prepare / Preflight / Live / Continue / History 对齐；
- Session Pack 冻结 expression + policy + resolved data path；
- Truth Model 硬规则有测试；
- Decision supersession 方向与历史保留是原子的；
- AI-extracted candidate 不进入长期 Home / History / Next Focus continuity；
- reviewed OpenQuestion / Risk / Objection 才能投影为 longitudinal Open Thread，并可显式 resolve；
- Conversation Goal lifecycle 与 Session frozen membership 有测试；
- Guidance Arbiter priority / silence / visibility / budget 有测试；
- Counterparty 不做隐藏心理事实化；
- participant consent / transparency 只记录用户报告，不伪装系统已验证/已通知；
- Local processing fail-closed；
- Manual + explicit-start AUTO Screen Context、Conversation Human Coach、desktop Private Overlay / Share Privacy 均已有真实 runtime；GitHub / Google Calendar / Google Drive / Gmail / Microsoft To Do / Local Markdown concrete opt-in providers 与 reviewed second-step external execution 已进入 beta.3，其中 GitHub 有真实测试账号 replay，Google / Microsoft real-account evidence 仍 pending；
- diagnostics 分 observed proxy 与 human-label metrics，并暴露 Pack / retrieval / state / arbiter / export-delete 等子系统健康；
- 全局 Conversation Search 返回 grounded Item + Space / Session / time / source；
- Ctrl+K Find Decision / Commitment / Open Question 与 current Session export 为真实 runtime；
- Deadline / temporal Commitment 使用 schema v6 time semantics，模糊时间 review-first；
- ad-hoc 只使用 Space-backed continuity，不制造 standalone 第二真相；
- README / canonical / Reality Report 不再写“v2 runtime 尚不存在”；
- PR #19 最终 CI 全绿。

---

# 20. 当前下一阶段

PR #19 已全绿并合并。当前正在进入：

1. Windows packaged Conversation Beta runtime evidence（PR #27 已实现 gate，证据等待当前 CI/Release workflow）；
2. Conversation 专属 packaged runtime screenshots（PR #27 已加入 BrowserWindow + fallback capture，等待 workflow 证据）；
3. local dogfood；
4. 真实 Project Sync / Design Review 小规模使用；
5. human-labeled Guidance evaluation；
6. 再决定：
   - Screen Context；
   - Human Coach；
   - Private Overlay；
   - Calendar / Docs connector；
   - external write-back execution；
   - Presentation / 1:1 / Client Call / Negotiation 的专属优化。

当前下一阶段按顺序是：

1. 当前公开下载是 `v2.0.0-beta.9`；post-beta.9 source 已继续关闭 Stable release handoff / human GO / current-main、schema v13 packaged runtime provenance、exact Python 3.13.16 environment 与 exact wheel SHA256 replay。**新的 Stable-readiness pilot 不应再以 beta.9 作为当前 source Stable handoff 的 canonical runtime baseline**；等待 `v2.0.0-beta.10` exact-SHA prerelease 成功后，使用 beta.10（Workspace v7 / Runtime Baseline v2 / Python Artifact Provenance v1）创建新的授权 Project Sync / Design Review pilot evidence；
2. 进行真实 Project Sync / Design Review 小规模使用；
3. 用现有 human-label tooling 标注 Recall Precision、Opportunity Precision、Interruption Regret、Useful Silence、continuity value 与 cognitive load；
4. 只有真实证据满足门槛后，才决定是否进入 stable v2 发布门禁；
5. 根据真实使用再决定六类 Profile 的专属行为优化优先级；
6. 外部依赖按独立能力推进：
   - Calendar / Docs / Mail / project-tracker read connectors：必须遵循 [Connector Capability Contract](Chengzhu_v2.0-R1_CONNECTOR_CAPABILITY_CONTRACT.md)，默认空 registry / fail-closed；
   - actual external execution：GitHub `issue.create`、Gmail `email.send`、Microsoft To Do `task.create` 与 Local Markdown `decision_log.write` 已有 concrete opt-in adapter；仍必须走 reviewed DraftAction → exact connection/target → capability re-check → second explicit Execute → audit。GitHub 已有 2026-10-11 专用测试账号 real replay，Google / Microsoft 仍需要 provider-specific real-account evidence；
   - Decision Log execution 已由 Local Markdown / Obsidian `decision_log.write` provider 收口：root path 只由 opaque env reference 解析且不进入 product.db，canonical relative .md target + traversal/backslash/symlink fail-closed；
   - MCP 仍只有 capability contract，没有 concrete adapter/auth/account runtime；
   - participant automatic chat notice / watermark；
   - Organization / shared team truth registry；
   - code signing、macOS signing/notarization 等发布治理。
7. stable v2 不再使用“感觉可以了”作为升级条件：真实 pilot + human-label 指标先通过 [Stable Promotion Evidence Gate](Chengzhu_v2.0-R1_STABLE_PROMOTION_GATE.md)，再进入独立 release review；PASS 不等于 PMF。

已经进入 beta.2 的 Human Coach、Share Privacy、Manual/AUTO Screen Context 不再列为“待实现”；它们下一步需要的是 dogfood / real-session evidence 与成熟度验证，而不是重复补一套 runtime。

以上剩余项不是“再补几个字段就能合法完成”的纯仓库 gap：要么依赖真实用户证据，要么依赖外部系统权限/执行结果，要么属于 stable release / platform governance。


---

## Beta.7 release-candidate freeze · 2026-10-13

Current published Conversation Beta remains `v2.0.0-beta.6 @ 38a70b719b2d5b0c9e8273e6a908fed9229ab706`. The next candidate is `v2.0.0-beta.7`, created to package the post-beta.6 Stable Policy v7 single-user cross-session binding correction before real-pilot Stable-readiness evidence is accepted.

Policy v7 changes no numerical quality threshold, no `min_n`, no launch-profile floor and no unique-event sample-unit rule. It only makes longitudinal continuity faithful to the product definition:

```text
same Space
+ same pseudonymous user_ref
+ >= 3 authorized Sessions
= qualifying cross-session continuity

mixed user_ref values inside one Space
= FAIL_CLOSED
```

beta.7 also carries the current published-Release-page authoritative-status hardening. Publication is not complete until exact-main CI, Windows package build, clean-install, GitHub draft download-back, downloaded SHA256 verification, downloaded-installer replay, packaged smoke, prerelease-channel preservation and public tag/source equality all pass.

```text
PUBLISHED_BETA = v2.0.0-beta.6
NEXT_BETA_CANDIDATE = v2.0.0-beta.7
CANDIDATE_STABLE_POLICY = v2.0-R1-stable-promotion-7
V2_STABLE_RELEASE = FALSE
REAL_USER_VALIDATED = FALSE
PMF_PROVEN = FALSE
```

Publication provenance: `docs/releases/V2_0_0_BETA_7_PUBLICATION_PROVENANCE.md`. Post-publication Policy v8 audit identified a material favorable-subset selection-bias defect in the Stable metric denominator, so the earlier “do not create beta.8” recommendation is superseded. `v2.0.0-beta.8` is now justified as an evidence-correctness prerelease candidate; it must complete a new exact-SHA release cycle before Policy v8 becomes packaged public truth.


---

## Post-beta.8 evaluator toolchain release step · 2026-10-13

beta.8 已将 Stable Policy v8 打包为公开 prerelease；post-beta.8 source 又关闭了 evaluator implementation drift：

```text
PILOT_WORKSPACE_CONTRACT = v2.0-R1-pilot-workspace-5
PILOT_TOOLCHAIN_FINGERPRINT_CONTRACT = v2.0-R1-pilot-toolchain-1
FROZEN_TOOLCHAIN_FILES = 6
FINALIZE_ON_TOOLCHAIN_DRIFT = FAIL_CLOSED
EVALUATE_ON_TOOLCHAIN_DRIFT = FAIL_CLOSED
```

因此新的执行顺序调整为：

1. 完成 `v2.0.0-beta.9` exact-SHA prerelease，把 workspace v5 / toolchain fingerprint 变成 packaged/public source truth；
2. 以 beta.9（或以后显式包含同等/更严格 provenance contract 的 prerelease）初始化新的 Project Sync / Design Review Stable-readiness workspace；
3. 运行真实授权 pilot、Quick Debrief、独立人工 review 与 complete frozen eligible-population coverage；
4. 只有 Policy v8 Stable readiness 真正 PASS 后，才进入 stable v2 人工 release review；
5. Stable release 仍不自动等于 REAL_USER_VALIDATED 或 PMF_PROVEN。

在 beta.9 发布完成前：

```text
CURRENT_PUBLIC_BETA = v2.0.0-beta.8
NEXT_BETA_CANDIDATE = v2.0.0-beta.9
REAL_USER_VALIDATED = FALSE
PMF_PROVEN = FALSE
```
