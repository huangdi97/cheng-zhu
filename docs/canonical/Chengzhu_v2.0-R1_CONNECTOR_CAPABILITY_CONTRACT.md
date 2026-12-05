# Chengzhu v2 Conversation Connector Capability Contract
## Post-beta.2 external integration boundary

**状态**：DESIGN COMPLETE / CAPABILITY REGISTRY AVAILABLE / INTEGRATION BOUNDARY IMPLEMENTED / SIX CONCRETE OPT-IN PROVIDERS  
**适用**：Calendar / Docs / Mail / project tracker / MCP / reviewed external write-back  
**主线边界**：PR #61 的 audited integration boundary 及 GitHub / Google Calendar / Google Drive / Gmail / Microsoft To Do adapters 已进入 main；2026-10-11 GitHub 专用私有测试仓库 real-account replay PASS；本 contract 继续纳入 Local Markdown reviewed `decision_log.write` provider。

---

## 1. Why this exists

beta.2 correctly fails closed when `connector_permissions` is non-empty, but a permanent blanket blocker is not a scalable integration model.

The connector boundary is now:

```text
Session Policy asks for capability
→ runtime capability registry resolves exact provider
→ Preflight either grants exact capability or blocks
→ grant is frozen into Session Pack
→ read data enters provenance as a source
```

No provider registration means no permission grant.

This does **not** mean Calendar / Mail / Docs / project-tracker integrations already exist.

---

## 2. Capability vocabulary

Read-only Session capabilities:

- `calendar.read`
- `docs.read`
- `mail.read`
- `project.read`

Reviewed execution capabilities:

- `email.send`
- `task.create`
- `issue.create`
- `decision_log.write`

Unknown strings are rejected.

---

## 3. Hard separation: read vs write

Session Policy `connector_permissions` is read-only.

It may never grant:

```text
email.send
task.create
issue.create
decision_log.write
```

A provider advertising write capabilities is still insufficient. Write execution must use a separate flow:

```text
Conversation Item / Continue
→ DraftAction
→ explicit user review
→ explicit target/provider
→ capability re-check
→ explicit execute
→ provider result/failure
→ immutable audit event
```

No “approved draft means external write succeeded”.

---

## 4. Provider registration truth

A real integration registers:

- provider_id;
- exact capabilities;
- runtime health;
- optional user-facing account label.

| Provider | Capabilities |
| --- | --- |
| Google Calendar | calendar.read |
| Gmail | email.send（send-only；mail.read 未实现） |
| Google Drive / Docs | docs.read |
| Microsoft To Do (Graph) | task.create only |
| Local Markdown / Obsidian | decision_log.write only |
| GitHub | project.read / issue.create |
| MCP | server-defined subset of canonical capability vocabulary |

默认仍然是：

```text
connected account = 0
```

GitHub、Google Calendar 与 Google Drive adapter 代码可随应用发布，但都必须显式 opt-in：

```text
CHENGZHU_GITHUB_CONNECTOR_ENABLE=1
CHENGZHU_GOOGLE_CALENDAR_CONNECTOR_ENABLE=1
CHENGZHU_GOOGLE_DRIVE_CONNECTOR_ENABLE=1
CHENGZHU_GOOGLE_MAIL_CONNECTOR_ENABLE=1
CHENGZHU_MICROSOFT_TODO_CONNECTOR_ENABLE=1
CHENGZHU_LOCAL_MARKDOWN_CONNECTOR_ENABLE=1
```

才注册为 `adapter_available=true`。Google Mail 当前只注册 `email.send`，不注册 `mail.read`；Microsoft To Do 当前只注册 `task.create`，不注册 Outlook/Calendar/Files read/write。MCP 仍不能仅凭 catalog 条目冒充真实 adapter。

---

## 5. Preflight

For every requested read capability Preflight must expose:

- requested capability;
- selected provider if available;
- blocked reason if unavailable;
- provider health;
- account label if explicitly safe to display.

Blocked reasons include:

task.create   → Microsoft Tasks.ReadWrite
decision_log.write → local.filesystem.markdown.write

Any blocked requested capability blocks Session start.

No placeholder provider can satisfy Preflight.

---

## 6. Session Pack

The frozen Pack must contain the connector resolution used at start:

- requested permissions;
- exact grants;
- provider ids;
- safe account labels;
- blocked list (normally empty for a started Session);
- registry health snapshot.

Changing provider/account/config after start does not silently rewrite the running Session Pack.

A future connector-sourced observation must point back to:

- capability;
- provider;
- external object id / immutable version where available;
- retrieval timestamp;
- visibility;
- content hash/version if supported.

---

## 7. Read data truth

Connector content is a **source**, not organizational truth.

Examples:

```text
Calendar event title
!= confirmed Decision

Mail sentence
!= confirmed Commitment

Project issue due date
!= reviewed Chengzhu Deadline
```

Promotion still follows Conversation review rules.

---

## 8. Failure and revocation

If a provider becomes unhealthy or authorization is revoked:

- new Preflight fails closed;
- running Session keeps its frozen Pack;
- new remote reads fail explicitly;
- no cached provider state is silently treated as fresh;
- external execution is not retried without explicit semantics;
- diagnostics must show the provider/capability degradation.

---

## 9. Privacy

Provider registry must never include:

- access tokens;
- refresh tokens;
- API keys;
- message bodies;
- document bodies;
- hidden personal identifiers not already intentionally exposed as account labels.

Connector raw data retention follows source-specific retention policy and user authorization.

---

## 10. Current repo truth

```text
create connection metadata
→ DISCONNECTED
→ verify adapter + credential reference + configured capability contract + provider identity health
→ CONNECTED
→ DISCONNECTED / ERROR / REVOKED
```

不提供“UI 直接把 status 改成 CONNECTED”的接口。

`CONNECTED` 表示 provider account identity / credential health 已验证；它不等于“任意目标资源的 capability 已证明”。对需要显式 target 的 provider（当前 GitHub / Google Calendar / Google Drive）：

- `project.read` 在真实 Sync 到具体 `owner/repo` 时证明；
- `calendar.read` 在真实 Sync 到具体 `calendar_id` 时证明；
- `docs.read` 在真实 folder probe + 完整 refresh 时证明；
- `issue.create` 在 reviewed + second explicit Execute 的真实 provider 响应时证明；
- 不使用 account-level health probe 冒充 target-level capability proof。

Revoke：

- 清除 opaque credential reference；
- 清除 sync cursor；
- 禁止未来 read/write；
- 不修改历史 Pack / snapshot / execution audit。

---

## 8. Preflight

请求 read capability 时，必须同时存在：

```text
registered adapter
+ CONNECTED account
+ exact capability grant
+ current adapter health
```

否则 fail-closed。

Preflight 冻结：

- requested capabilities；
- provider id；
- connection id；
- safe account hint；
- blocked reasons；
- explicit selected connector snapshot ids。

Start 必须先执行一次最新 Preflight/health + context fingerprint 校验，然后把**这次已经验证并进入 fingerprint 的 connector runtime 原样冻结到 Session Pack**。freeze_pack 不得再独立 resolve 第二套 provider health 结果，否则 Preview 与 Pack 可能发生 TOCTOU 漂移。

No placeholder provider.

---

## 9. Immutable external snapshot

外部 read 不是“每次 Live 重新查最新远程状态”。

路径：

```text
CONNECTED account
→ explicit Sync
→ adapter.read_context
→ immutable normalized snapshot
→ user selects snapshot in Space
→ Preflight
→ Session Pack freeze
```

snapshot provenance：

- provider；
- connection；
- capability；
- external kind；
- external id；
- content hash；
- occurred_at；
- visibility。

同一个 external object 内容变化后生成新 snapshot，不覆盖旧 snapshot。

---

## 9.1 Snapshot provenance hardening

schema v9 冻结以下规则：

```text
snapshot identity =
space_id
+ connection_id
+ capability
+ external_kind
+ external_id
+ Chengzhu canonical content_hash
```

- 相同外部对象同步到不同 Space 时必须形成各自 Space-scoped snapshot row；
- provider 自报 content hash 仅作为 provenance metadata 保存，不控制 Chengzhu identity；
- Space 不能持久化别的 Space 的 snapshot id；
- 每个 read capability 独立维护 sync cursor，禁止 Calendar / Docs / Mail / Project cursor 串流；
- 已开始 Session 继续使用 frozen snapshot，不被后续 Sync 改写。

---

## 10. External source authority

所有 connector snapshot 默认：

```text
authority = REFERENCE_SOURCE
```

即：

```text
Calendar event != Decision
Mail sentence != Commitment
GitHub issue != reviewed Deadline
```

必须继续走 Conversation review 才能升级长期 truth。

---

## 11. Session Pack

Pack 冻结：

- selected snapshot；
- snapshot content/provenance；
- exact connection grant；
- provider id；
- account hint；
- capability；
- content hash。

开始后：

- 新 Sync 不修改 Pack；
- account disconnect/revoke 不修改 Pack；
- provider health 变化不修改 Pack。

---

## 12. Manual Ask

Manual Ask 可以查询 frozen connector snapshot。

排序仍尊重 truth authority：

```text
CONFIRMED_TRUTH
> frozen personal evidence
> frozen reference source
> connector REFERENCE_SOURCE
> Quick Note
> screen/transcript observations
```

Connector 不因 provider 品牌而提高 truth authority。

---

## 13. Reviewed external execution

DraftAction mapping：

```text
FOLLOWUP_EMAIL_DRAFT
→ email.send

CREATE_TASK_DRAFT
→ task.create

CREATE_ISSUE_DRAFT
→ issue.create

UPDATE_DECISION_LOG_DRAFT
→ decision_log.write
```

流程：

```text
DRAFT
→ APPROVED
→ select CONNECTED account with exact write grant
→ create Execution Request (PENDING/BLOCKED)
→ second explicit Execute
→ EXECUTING
→ SUCCEEDED / FAILED / UNKNOWN_OUTCOME / BLOCKED
```

仅 provider **显式返回 boolean `ok=true`** 才可表示 `SUCCEEDED`。

`UNKNOWN_OUTCOME` 用于 timeout、transport exception、进程中断或缺少明确 `ok` 的 malformed outcome；它表示“外部副作用可能已经发生，但 Chengzhu 无法确认”，因此禁止直接 retry。

---

## 14. Idempotency

Execution Request 生成稳定 idempotency key，至少绑定：

- DraftAction；
- DraftAction version/update time；
- connection；
- capability；
- operation；
- target。

已经 `SUCCEEDED` 的 audit row 再次 Execute 不重复外部调用。

Idempotency key 只是 contract input，不等于所有 provider 天生幂等。Concrete adapter 必须真实把该 key 映射到 provider 的幂等机制，才能声明 provider-level retry safety。

明确失败的结果 envelope：

```json
{"ok": false, "error": "...", "retry_safe": false}
```

只有 `retry_safe=true` 时，Chengzhu 才允许对同一 audit row 再次 Execute。

---

## 15. Failure / revocation

Provider unhealthy、credential 被撤销或 capability 不再存在时：

- 新 Preflight fail-closed；
- 新 Sync 明确失败；
- external execution 在执行前重新校验；
- 已开始 Session 继续保留 frozen Pack；
- 不把 stale provider state 当 fresh；
- provider 明确 `ok=false` 记录 `FAILED`；
- transport exception / timeout / malformed outcome 记录 `UNKNOWN_OUTCOME`；
- `UNKNOWN_OUTCOME` 不改成 FAILED，也不能直接重试；
- 必须先在 provider 侧核对并记录 reconciliation；
- `CONFIRMED_SUCCEEDED` 保留为 USER_REPORTED_PROVIDER_CHECK，不伪造原 adapter 的 `ok=true`；
- `CONFIRMED_NOT_APPLIED` 才能把同一 audit row 标为 `retry_safe=true`；
- 任何失败/不确定结果都不改写 Conversation truth 或 DraftAction approval。

---

## 16. Privacy / sanitization

Connector snapshot 的 external id / title / excerpt / provider hash / metadata，以及 execution response 都必须做 value-level / key-level secret sanitization。

Reviewed DraftAction 进入 Execution Request 时也必须先生成 provider-safe payload：

- secret/token-shaped value 不得进入 execution audit 的 request；
- 不得原样发给 provider；
- audit 中冻结 `outbound_redaction_applied = true/false`；
- 若发生脱敏，第二次显式 Execute 前 UI 必须让用户看到“实际外发 payload 与本地 Draft 可能不同”。

Provider URL 只保留：

```text
scheme + host + path
```

userinfo / query / fragment 删除。除了按 key 删除 token/secret/auth 字段外，还要对普通字符串中的明显 credential-shaped value 做 redaction；opaque credential reference 也不能用 `provider:/plugin:` 外壳夹带真实 token。

---

## 17. Retention

普通 retention 可以清理：

- 未被 Space 选中；
- 超过 connector snapshot retention；
- 未冻结成 active source 的 snapshot row。

必须保留：

- Space 当前 selected snapshot；
- Session Pack 内 frozen copy；
- external execution audit；
- 被 execution audit 引用的 DraftAction。

---

## 18. Export

允许导出：

- public connection metadata；
- snapshot provenance；
- external execution audit。

禁止导出：

- credential_ref；
- token；
- secret；
- authorization material。

Manifest：

```text
contains_external_secrets = false
credential_refs_exported = false
```

---

## 19. Diagnostics

状态语义：

```text
NOT_CONFIGURED
ADAPTER_AVAILABLE_NOT_CONNECTED
CONNECTED
```

另报告：

- catalog；
- registered adapters；
- connections；
- connected count；
- snapshot count；
- execution count。

---

## 19.5 GitHub real provider

首个真实 provider 采用 GitHub REST：

```text
project.read
→ GET /repos/{owner}/{repo}/issues
→ filter pull_request rows
→ immutable ISSUE snapshot
→ explicit Space selection
→ Session Pack freeze

CREATE_ISSUE_DRAFT
→ APPROVED
→ exact GitHub connection
→ explicit owner/repo target
→ Execution Request
→ second Execute
→ POST /repos/{owner}/{repo}/issues
→ provider ok=true / FAILED / UNKNOWN_OUTCOME
```

安全约束：

- fine-grained PAT 最小权限只需 Issues read/write；
- token 不进入 product.db，不进入前端，不进入 export；
- product.db 只保存 `provider:github:env:<ENV_VAR>`；
- verify 时真实调用 `/user`；
- Sync 与 write target 都必须显式填写 `owner/repo`；
- GitHub issues endpoint 返回的 Pull Request 必须过滤；
- provider 5xx / transport failure 继续走 UNKNOWN_OUTCOME，不自动 retry；
- issue body 带 Chengzhu execution marker，便于 provider-side reconciliation；
- 2026-10-11 已有专用私有测试仓库真实 token/account/runtime replay，允许声明 `GITHUB_REAL_TEST_ACCOUNT_REPLAY = PASS` 与 `GITHUB_REAL_ISSUE_CREATE_EVIDENCE = PASS`；这不等于任意用户的 GitHub account 已连接。

实现与使用说明见：

- [GitHub Conversation Connector](../architecture/GITHUB_CONVERSATION_CONNECTOR.md)

---

## 19.9 Microsoft To Do reviewed task-create provider

当前 `MICROSOFT_GRAPH` catalog 已从泛 Graph placeholder 收窄为唯一真实实现：

```text
CREATE_TASK_DRAFT
→ APPROVED
→ exact Microsoft To Do connection
→ target = default / explicit task-list id
→ Execution Request
→ second Execute
→ POST /me/todo/lists/{listId}/tasks
→ provider ok=true / FAILED / UNKNOWN_OUTCOME
```

最小 delegated permission：

```text
Tasks.ReadWrite
```

边界：

- adapter 默认不注册；只有 `CHENGZHU_MICROSOFT_TODO_CONNECTOR_ENABLE=1` 才 available；
- token 只通过 `provider:microsoft-graph:env:<ENV_VAR>` opaque ref 解析；
- Verify 使用 To Do list probe，只证明 Tasks.ReadWrite 当前可用于 To Do lists；
- 不实现 Outlook Mail / Calendar / OneDrive / Planner；
- 不实现 task read sync / background mirror；
- `default` target 在 Execute 时解析 built-in `defaultList`；
- 也允许用户显式填写 task-list id；
- provider 没有 Chengzhu 可依赖的 create-task idempotency primitive，因此 ambiguous outcome 必须进入 `UNKNOWN_OUTCOME`；
- 没有真实 Microsoft OAuth/account/runtime replay 前，不得声明真实 Task 已创建。

实现说明：

- [Microsoft To Do Conversation Connector](../architecture/MICROSOFT_TODO_CONVERSATION_CONNECTOR.md)

---

## 19.10 Local Markdown / Obsidian reviewed Decision Log provider

当前 `LOCAL_MARKDOWN` concrete adapter 只实现：

```text
UPDATE_DECISION_LOG_DRAFT
→ APPROVED
→ exact Local Markdown connection
→ relative .md target under configured root
→ Execution Request
→ second Execute
→ atomic local Markdown append
→ provider ok=true / FAILED / UNKNOWN_OUTCOME
```

边界：

- adapter 默认不注册；只有 `CHENGZHU_LOCAL_MARKDOWN_CONNECTOR_ENABLE=1` 才 available；
- product.db 只保存 `provider:local-markdown:env:<ENV_VAR>`，实际 root path 只从 backend process environment 解析；
- Verify 只证明 root 当前存在且可读写，不读取/索引 vault 内容；
- capability = `decision_log.write`，scope = `local.filesystem.markdown.write`；
- target 只能是 root 下相对 `.md` 路径，拒绝绝对路径、`..`、反斜杠 target、symlink target 与 root escape；
- existing target 超过 10 MiB 时在读取前拒绝；
- outbound payload 若被安全层脱敏修改，则拒绝写入，要求用户重新审核；
- write 使用同目录 temp + fsync + `os.replace`；
- 文件中写入 `chengzhu-execution:<idempotency_key>` marker，重复 Execute 可 provider-level 去重；
- replace 后异常继续由共享边界记录 `UNKNOWN_OUTCOME`，禁止自动 retry；
- 不提供 docs.read、目录枚举、搜索、删除、rename、shell、Git commit/push。

实现说明：

- [Local Markdown Decision Log Connector](../architecture/LOCAL_MARKDOWN_DECISION_LOG_CONNECTOR.md)

---

## 20. 当前 repo truth

截至 2026-10-11，repo engineering truth 允许声明：

```text
CONNECTOR_CAPABILITY_CONTRACT = IMPLEMENTED
CONNECTOR_REGISTRY_DEFAULT = FAIL_CLOSED
EXTERNAL_INTEGRATION_BOUNDARY = IMPLEMENTED
IMMUTABLE_EXTERNAL_SNAPSHOT_PATH = IMPLEMENTED
REVIEWED_TWO_STEP_EXECUTION_BOUNDARY = IMPLEMENTED
AMBIGUOUS_EXTERNAL_OUTCOME_GUARD = IMPLEMENTED
GITHUB_PROVIDER_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
GITHUB_REAL_TEST_ACCOUNT_REPLAY = PASS
GITHUB_REAL_ISSUE_CREATE_EVIDENCE = PASS
GOOGLE_CALENDAR_PROVIDER_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
GOOGLE_DRIVE_PROVIDER_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
GOOGLE_MAIL_PROVIDER_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
MICROSOFT_TODO_PROVIDER_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
LOCAL_MARKDOWN_DECISION_LOG_ADAPTER = RUNTIME_AVAILABLE_OPT_IN
```

Not allowed yet:

```text
CALENDAR_CONNECTOR_AVAILABLE = TRUE
MAIL_CONNECTOR_AVAILABLE = TRUE
DRIVE_ACCOUNT_CONNECTED = TRUE
REAL_DRIVE_DOCUMENT_SYNC_PROVEN = TRUE
CALENDAR_ACCOUNT_CONNECTED = TRUE
PROJECT_TRACKER_ACCOUNT_CONNECTED = TRUE
GOOGLE_ACCOUNT_CONNECTED = TRUE
MICROSOFT_ACCOUNT_CONNECTED = TRUE
REAL_MICROSOFT_TASK_CREATE_PROVEN = TRUE
ARBITRARY_USER_GITHUB_ACCOUNT_CONNECTED = TRUE
MCP_SERVER_CONNECTED = TRUE
ALL_PROVIDER_REAL_EXTERNAL_ACTION_EVIDENCE = TRUE
```

进一步实现细节见：

- [Conversation Integration Boundary](../architecture/CONVERSATION_INTEGRATION_BOUNDARY.md)
- [Google Drive Conversation Connector](../architecture/GOOGLE_DRIVE_CONVERSATION_CONNECTOR.md)
- [Local Markdown Decision Log Connector](../architecture/LOCAL_MARKDOWN_DECISION_LOG_CONNECTOR.md)

外部 provider 真正接线后，仍需独立 adapter tests、授权 evidence、runtime replay 与 external result evidence。
