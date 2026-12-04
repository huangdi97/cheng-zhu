# Chengzhu V2 — Privacy & Policy Audit（Phase B / Phase C）

Scope: `backend/services/privacy/*`, `backend/services/storage/resume_history.py`,
`frontend/src/lib/privacyCopy.ts`, `backend/services/intelligence/policy.py`,
`backend/api/assist/*`, `backend/api/coach/*`, `backend/services/coach.py`.

Baseline: `1700342684666ff189c7066b5575ca9bdf208384`（= `origin/main`）。
本文件区分三类结论：**已修复并验证** / **已复现未修复** / **未验证（阻塞）**。

---

## 1. P0-B1（已修复）：两张加密字段被拼成一个 base64 再判定

### 1.1 缺陷

`backend/services/privacy/exposure.py`（修复前 `_resume_rows`）：

```python
rows = conn.execute("SELECT resume_summary, preview FROM resume_entries").fetchall()
for summary, preview in rows:
    result["total"] += 1
    combined = f"{summary or ''}{preview or ''}"          # ← 两个独立信封拼成一个
    if _looks_protected(combined):                        # ← 再当作一个 base64 解析
        result["protected"] += 1
```

`_looks_protected` 用 `base64.b64decode(value, validate=True)` 解析整串再比对 magic。

写入侧（`resume_history._seal`）对**两个字段分别**调用 `at_rest.protect_text()`，
因此库里是「两个 base64 信封」；把它们拼接后，第二个信封的 base64 padding 落在字符串中间，
`b64decode` 直接抛错 → 该行被判为「明文」。

### 1.2 复现（本机 Windows + 真实 DPAPI，长度扫描）

用修复前的算法对**真实 DPAPI 信封**做长度扫描（summary = `"S"*n`，preview = `"P"*n`，
两者都由 `at_rest.protect_text` 生成）：

```
len | 旧算法判定 | summary 有信标记 | preview 有信标记
  1 | protected  | True            | True
 15 | protected  | True            | True
 16 | 明文       | True            | True     <-- 误报
 20 | 明文       | True            | True     <-- 误报
 40 | 明文       | True            | True     <-- 误报
长度 ≥16 的全部样本（16..40）均被误判为明文；0 长度同样被判为明文。
```

（探针脚本：`$PI_SCRATCH_DIR/repro_old2.py`，本地运行，未提交。）

对照另外两个方向，同一探针给出：

```
summary 加密 + preview 明文（ASCII，n=0..40）→ 旧算法判为 protected 的样本：0 例
summary 明文 + preview 加密（ASCII，n=0..20）→ 旧算法判为 protected 的样本：0 例
两个字段均明文（控制组）                      → 判为 protected：0 例
```

**结论（按实测方向陈述）**：该缺陷在本机的实测方向是**误报明文（fail-loud）**，而不是漏报。
任何长度 ≥16 字符的简历（即所有真实简历）在 Windows 上都会被报告成
「N 条简历文本仍为明文」，`verdict = exposed`。这使自检报告失去可信度：
用户无法区分「真的明文」与「长度恰好不巧」，而报告的真实用途正是让两者可区分。

（`_looks_protected` 里 `for candidate in (value or "",)` 的单元素循环、以及
`combined` 的长度敏感性属于同一处设计缺陷的症状。）

### 1.3 修复

`exposure.py` 重写为**逐字段**判定 + 逐字段验证：

| 字段状态 | 判定条件 |
| --- | --- |
| `empty` | `None` 或 `""` |
| `unreadable` | 非字符串 |
| `protected` | 单列 base64 解码后带 magic，且本机 `unprotect()` **成功** |
| `protected_unverifiable` | 带 magic，但本平台无 DPAPI（无法证明可解密） |
| `undecryptable` | 带 magic，但本机 `unprotect()` 失败（别的账户/机器加密） |
| `damaged` | 以信封前缀开头但已不是合法 base64（截断/损坏） |
| `plaintext` | 其余一切（历史明文、普通 base64 文本） |

行级状态（互斥，优先级自上而下）：`empty` → `exposed`（任一字段明文）→ `protected`（全部
非空字段 protected）→ `unverified`（含可解密但不可验证）→ `damaged`。

聚合：

```json
"resume_rows": {
  "db_present": true, "db_readable": true, "total": N,
  "protected": n, "partial": n, "exposed": n,
  "unverified": n, "damaged": n, "empty": n,
  "fields": {"resume_summary": {"protected": n, "plaintext": n, ...},
             "preview":        {"protected": n, "plaintext": n, ...}},
  "status": "PROTECTED|PARTIAL|EXPOSED|UNKNOWN|EMPTY|NOT_PRESENT|UNREADABLE",
  "note": null
}
```

`at_rest.py` 新增可供审计层调用的单列原语（不改变既有 `protect/protect_text` 契约）：

- `envelope_bytes(value)` — 单列解码，失败返回 `None`
- `looks_protected_text(value)` / `looks_damaged_text(value)`
- `verify_text(value)` → `ok | failed | unsupported`（真正尝试解密）
- `ENVELOPE_PREFIX`（修复标注损坏信封）

### 1.4 覆盖矩阵（B1 要求的每一项都有测试）

`backend/tests/test_privacy_exposure.py`（Windows/Linux 结果确定，使用确定性信封 fixture）：

| 要求 | 测试 |
| --- | --- |
| 两个字段均受保护 | `test_two_envelopes_are_counted_per_column_not_as_one_payload`、`test_both_columns_sealed_end_to_end_on_this_platform` |
| 仅 summary 受保护 | `test_only_summary_protected_is_named_as_partial` |
| 仅 preview 受保护 | `test_only_preview_protected_is_named_as_partial` |
| 两个字段均明文 | `test_both_columns_plaintext_is_exposed`、`test_scan_calls_out_plaintext_rows` |
| 空字段 | `test_empty_columns_are_not_an_exposure_and_not_a_pass`、`test_single_column_classification[None/" "]` |
| 损坏的 Base64 | `test_damaged_envelope_is_neither_clean_nor_plaintext`、`test_single_column_classification[damaged]` |
| 正确标记但无法解密 | `test_marker_that_cannot_be_opened_is_reported_as_such` |
| 别的机器加密（无法验证） | `test_envelope_from_another_machine_is_unknown_not_clean` |
| 历史明文兼容 | `test_historical_plaintext_still_reads_and_is_still_flagged` |
| 读取失败（库存在但打不开） | `test_unreadable_database_is_unknown_not_clean`、`test_unreadable_upload_file_is_not_counted_as_protected` |
| 数据库不存在 ≠ 无法访问 | `test_missing_database_is_not_clean_and_not_zero_rows_of_proof` / `test_unreadable_database_is_unknown_not_clean` |
| 旧库缺列 | `test_database_without_text_columns_is_unknown` |
| 结果不随文本长度改变（回归） | `test_the_answer_does_not_depend_on_text_length[0/1/2/3/7/11]` |

`backend/tests/test_at_rest.py` 新增：`test_one_column_is_one_envelope`、
`test_damaged_envelope_is_recognised_as_ours_but_broken`、
`test_verification_separates_unsupported_from_failed`、
`test_verification_confirms_a_real_envelope`（win32）、
`test_verification_rejects_an_envelope_for_another_purpose`（win32）。

实测：`pytest tests/test_privacy_exposure.py tests/test_at_rest.py -q` → **45 passed**。

---

## 2. P0-B2（已修复）：加密失败不再伪装成成功

修复前：`protect()` 捕获所有异常并 `return None`，`protect_text()` 随后原样返回明文；
调用方无从知道「平台不支持」与「尝试失败」的区别，也从未留下任何痕迹。

修复后（`at_rest.py`）：

```python
PROTECTED / UNSUPPORTED / FAILED / EMPTY          # 单次尝试的结果
REQUIRED_PROTECTION / BEST_EFFORT_PROTECTION      # 每类资产的策略
ASSET_POLICY = {"resume uploads": REQUIRED_PROTECTION,
                "resume text columns": REQUIRED_PROTECTION}
protect_outcome(data)      -> Protection(status, data, error)
protect_text_outcome(text) -> TextProtection(status, text, error)
failures() / reset_failures()                     # 进程内失败计数 + 最后一次原因
status()["failures"] / status()["asset_policy"]   # 可被 exposure / UI 读取
```

行为保持：

- 加密失败时**仍然完成写入**（不因加密失败丢掉用户上传），但状态变为 `FAILED`，
  失败原因与次数被记录，并通过 `exposure.scan()` 变成一条真实 gap：
  「本次运行中有 N 次加密失败，相关写入留在明文」。
- 非 Windows 平台是 `UNSUPPORTED`（不是失败），不与失败混淆；`failures()` 不会被污染。
- 未改动任何存储语义、表结构、schema 版本（仍为 v13），因此**不需要迁移、回滚或恢复方案**。

测试：`test_empty_input_is_not_a_dpapi_failure`、`test_unsupported_platform_is_not_recorded_as_a_failure`、
`test_protection_failure_is_recorded_and_says_why`、`test_protect_keeps_its_old_contract`、
`test_status_reports_the_asset_policy_and_the_failures`、
`test_protection_failures_in_this_process_are_not_silent`（映射到 gap 文案）。

**残余风险（未关闭，明确记录）**：上传 HTTP 响应目前不会携带「本次写入未能加密」的警告，
用户只能在自检里看到累计失败。建议的下一步（本轮未做，避免扩大改动面）：
`POST /api/resume/upload` 返回字段增加 `protection: "PROTECTED" | "FAILED" | "UNSUPPORTED"`，
前端在 `FAILED` 时给出一次非阻塞提示。

---

## 3. P0-B3（已修复）：未知不再等于安全

修复前的三个具体问题与修复：

| 问题 | 修复前 | 修复后 |
| --- | --- | --- |
| 磁盘加密状态未知 | `gaps` 为空 → `verdict = "clean"` | 进入 `unknowns[]`，`verdict = UNKNOWN` |
| BitLocker 查错盘 | `os.environ.get("SystemDrive","C:")` | `_volume_root(data_dir())`，报告实际盘符 `volume` |
| 数据目录/上传目录不可读 | 返回 `total: 0` / `[]`，看起来像「干净」 | `status: "unreadable"` + `note`，并进入 `unknowns[]` |
| WAL / SHM 体积 | 未统计 | 每个 `.db` 条目带 `wal_bytes` / `shm_bytes` |

新的顶层 `verdict` 取值：`PROTECTED | EXPOSED | UNKNOWN`（不再有 `clean`）。
判定顺序：有任何 `gaps` → `EXPOSED`；否则有任何 `unknowns` → `UNKNOWN`；否则 `PROTECTED`。

契约变更影响面（已核查）：`/api/privacy/exposure` 的前端消费者只有
`frontend/src/lib/api.ts` 的类型声明，**没有任何页面读取该接口**，因此不涉及 UI 断言/截图变化；
类型已同步（并补齐 `unknowns`、`databases`、`resume_rows`、`disk_encryption.volume`）。
`databases` 由数组变为 `{status, files, note}`，仓库内唯一使用它的测试已随之更新。

测试：`test_undetermined_disk_encryption_is_not_a_pass`、`test_undetermined_encryption_is_reported_as_unknown`、
`test_bitlocker_asks_about_the_volume_that_holds_the_data`（win32）、`test_volume_root_follows_the_data_directory`、
`test_unreadable_upload_file_is_not_counted_as_protected`、`test_endpoint_returns_the_report`。

---

## 4. B4 — 剩余明文资产（threat model + 决策，**未实现**）

本机数据目录中**仍然明文**、且**本轮未改动**的资产（仅静态审阅，未做逐表扫描）：

| 资产 | 现状 | 泄露面 |
| --- | --- | --- |
| Goal / JD / 公司岗位 | 明文 SQLite | 同步盘、备份、其他同用户进程 |
| Session transcript（面试/对话） | 明文 SQLite | 同上，且包含双方原话 |
| Facts / Stories / Candidate 事实 | 明文 SQLite | 同上 |
| Knowledge Base 文档 | 明文 + 需要检索 | 同上 |
| FTS 索引 | 明文 | 索引本身可还原关键词；字段级加密与检索能力冲突 |
| API credentials | `config.json` | 明文（历史实现），不在本轮范围 |
| 日志 / 临时文件 / crash report | 明文 | 未逐一核验 |

**为什么本轮不做**：指令要求「先形成可验证的架构决策记录，再进行最小充分实现」，
且不得为宣称全量加密而破坏检索、迁移或用户恢复能力。上述 6 类资产需要 ADR +
迁移/回滚方案 + 索引策略（FTS 与字段级加密不可同时满足子串检索），
其设计决策属于产品所有者级判断，不能由本轮自动代理代替决定。已在
`CHENGZHU_V2_FINAL_REALITY_REPORT.md` 中记为 `PARTIALLY_IMPLEMENTED` + 待决。

可复核的既有事实：`docs/privacy/PRIVACY_AND_POLICY.md` 与本轮代码不一致之处见 §5。

---

## 5. 已复现未修复：用户可见隐私文案与代码行为不一致（P1）

`frontend/src/lib/privacyCopy.ts`：

```ts
export const LOCAL_DATA_COPY =
  '上传的原始简历文件由当前 Windows 账户加密保护（DPAPI）；简历文本、目标与对话记录仍以明文 SQLite 保存在本机数据目录，不做云端同步。…'
```

而 `backend/services/storage/resume_history.py` 在 **PR #163 之后**已对
`resume_summary` 与 `preview` 两列调用 `_seal()` → `at_rest.protect_text()`，
即 **简历文本在 Windows 上已被 DPAPI 加密**（`backend/tests/test_at_rest.py::test_resume_text_columns_are_not_plaintext_on_disk`
在 win32 上断言库里找不到明文标记）。

因此该文案对「简历文本」的描述已经过时（低估了实际保护）。

**为什么本轮没有直接改文案**：`privacyCopy.test.ts` 有断言 `expect(LOCAL_DATA_COPY).toContain('明文')`，
且该文案在 Settings 中渲染 → 修改会改变视觉基线；仓库内的像素基线是 **`*-linux.png` / `*-darwin.png`**
（`frontend/e2e/__screenshots__/visual.spec.mjs/`，共 38 个，无 win32），
本轮环境无法生成 Linux 基线，若改文案则 `e2e-visual` 必红且无法在本机取证。故本轮只记录，不改动。

**建议补丁（待人工决定措辞后执行，同时更新 `privacyCopy.test.ts` 与 Linux 基线）**：

```diff
-  '上传的原始简历文件由当前 Windows 账户加密保护（DPAPI）；简历文本、目标与对话记录仍以明文 SQLite 保存在本机数据目录，不做云端同步。建议开启系统磁盘加密（BitLocker / FileVault）。'
+  '上传的原始简历文件与解析出的简历文本由当前 Windows 账户加密保护（DPAPI）；目标、对话记录与知识库仍以明文 SQLite 保存在本机数据目录，不做云端同步。建议开启系统磁盘加密（BitLocker / FileVault）。'
```

---

## 6. Phase C — Policy & Consent 审计（**已复现，未修复**）

自动化现状：`backend` 全量测试包含既有 policy 测试且全部通过（见
`CHENGZHU_V2_RUNTIME_ACCEPTANCE.md`）。下面是只读审计发现的**语义级**问题，
每条都有 file:line 依据，按「方向」分类：PERMISSIVE = 会放宽用户授权，CONSERVATIVE = 偏严。

| # | 方向 | 严重度 | 事实 | 位置 |
| --- | --- | --- | --- | --- |
| C1 | PERMISSIVE | 高 | `resolve_policy_mode` 对未知/拼错值回落到 **AI_ALLOWED**（最宽松）：「so a typo never silently blocks guidance」 | `backend/services/intelligence/policy.py:26-29` |
| C2 | PERMISSIVE | 高 | 自动作答闸门读 **cfg**，不读冻结 Pack：`auto_answer_allowed(cfg)`；且异常时 `except Exception: return True`（fail-open） | `backend/services/question_turn_parser.py:286-299` |
| C3 | PERMISSIVE | 高 | Pack 的 `ai_policy` 是唯一未经 `normalize_policy` 的轴；`/pack/freeze` 接受自由文本 `ai_policy: str = ""` | `backend/services/intelligence/interview_pack.py:331`、`backend/api/intelligence/r2_router.py:283` |
| C4 | PERMISSIVE | 中 | 实时答案闸门 fail-open：`except Exception: pass  # A policy-module failure must never block the realtime path` | `backend/api/assist/answer_worker.py:1127-1129` |
| C5 | PERMISSIVE | 中 | 冻结 Pack 读取失败时降级为 cfg policy（`frozen = None` → `ephemeral_pack(session_id, cfg)`） | `backend/services/intelligence/interview_pack.py:468-475` |
| C6 | PERMISSIVE | 中 | Human Coach 的 `state` 端点只做 `_auth`，不做 `_guard`（策略 + 速率）：策略中途收紧为 HUMAN_FORBIDDEN 后，transcript / ai_cue / resume_jd 仍可读到 TTL 结束 | `backend/api/coach/router.py:197-205` vs `:270-278` |
| C7 | PERMISSIVE | 中 | `_HELPER` 路由同时挂在主 app 上（`app.include_router(coach_api.helper_router)`），而 `/coach` 不在 `_AUTH_PROTECTED_PREFIXES = ("/api/", "/docs/", "/redoc/")` 内 | `backend/main.py:267`、`backend/main.py:179-183` |
| C8 | PERMISSIVE | 中 | `AI_LIMITED` 语义（「live guidance allowed, auto-answer off」）在 Pack 侧从未被单独执行：包闸门只排除 `AI_FORBIDDEN` | `backend/services/intelligence/policy.py:37-42` |
| C9 | CONSERVATIVE | 低 | 屏幕解题闸门读 cfg 且要求 ALLOWED/EXPECTED，忽略 Pack 的 `screen_context_policy`；AI_LIMITED 下即使冻结 Pack 允许也会拒绝 | `backend/api/assist/routes.py:33-43`、`policy.py:71-73` |
| C10 | CONSERVATIVE | 低 | `/assist/start`、`/assist/capture-server-screen` 无策略检查（只捕获、不生成；生成仍在下游被拦） | `backend/api/assist/routes.py:55-98`、`:258-265` |
| C11 | 观察 | 低 | Pack 的屏幕策略词表 `OFF/ON_REQUEST/ALLOWED` 与 Conversation 的 `OFF/MANUAL/AUTO` 不一致，跨词表时被归一化为默认值 | `interview_pack.py:38` vs `conversations.py:156` |

**为什么不在这轮改**：C1–C8 的修复会改变实时路径的授权语义（`AI_LIMITED` 的含义、
未知值回落方向、fail-open → fail-closed、Coach 的 per-request 策略复检）。这些改动必须
同时满足：冻结 Pack 的历史兼容、既有 `r2_eval` 门禁、以及「不明确授权时保守处理」的产品判断。
本轮已把每条都定位到具体行，但**没有**足够时间完成「威胁建模 + 兼容性分析 + 回归测试」这一整套，
因此按指令要求「准确记录阻塞、继续其他工作、不得用模拟数据冒充真实证据」处理，
状态记为 `POLICY_CLOSURE = OPEN_FINDINGS`。

**建议的修复顺序（下一轮）**：
1. C1（未知值 → 保守）+ C3（freeze 入口校验 ai_policy）：输入边界先收紧，风险最高、改动最小。
2. C2/C8（自动作答读冻结 Pack；`AI_LIMITED` 显式禁自动）——需要新增回归：pack=AI_LIMITED + cfg=AI_ALLOWED 时不得自动作答。
3. C6/C7（Coach：state 也过 `_guard`；主 app 上的 `/coach` 纳入 token 中间件）。
4. C4/C5（fail-closed + 显式降级事件），需要先定义「策略模块不可用」时的用户可见行为。

---

## 7. 安全/供应链（本轮实测部分）

| 项目 | 结果 |
| --- | --- |
| backend `ruff check .` | All checks passed |
| `py_compile`（main.py / pipeline.py / router.py + 本轮两个模块） | exit 0 |
| `generate_third_party_notices.py --check` | exit 0（`faster-whisper` 在本机未安装，由 Windows release job 校验） |
| `check_release_version.py` | exit 0 |
| npm audit（frontend/desktop） | **未运行**（本轮未改动依赖；CI `dependency-security` job 在 main@1700342 为 success） |
| Electron `contextIsolation` / sandbox / IPC 输入校验 | **未复核**（本轮未触碰 desktop 代码） |
| Secret scan | **未运行**（无新增凭据；改动仅源码与测试） |
| SBOM | 未生成（沿用 CI 既有依赖证据机制） |

---

## 8. 平台结论

- Windows：DPAPI 实现真实可用，本轮全部 win32 断言（含真实加解密往返、purpose 隔离、
  两列均加密的端到端扫描）为 **通过**。
- macOS：`at_rest` 无实现（`available() == False`），自检会报告 `UNSUPPORTED` 并计入 gap；
  本轮**无 macOS 环境**，因此 `BLOCKED_PLATFORM`，不声明任何 macOS 保护能力。
- Linux：`available() == False`，自检恒为 `EXPOSED`（gap：当前平台没有静态加密实现）。
  这是刻意的：CI 在 Linux 上跑，不代表 Linux 用户被保护。

---

## 9. 本轮隐私结论

```
P0-B1 简历加密状态统计（两列拼接）      FIXED / AUTOMATED_VERIFIED（win32 真实 DPAPI 复现）
P0-B2 加密失败被伪装成成功             FIXED / AUTOMATED_VERIFIED（失败计数 → gap）
P0-B3 未知被算成干净 + 查错盘           FIXED / AUTOMATED_VERIFIED
B4   其余明文资产的长期方案            DESIGNED_ONLY（未实现，待 ADR）
文案与代码不一致（简历文本）           REPRODUCED / NOT FIXED（有明确原因与补丁）
Phase C 策略与同意闭包                 REPRODUCED / OPEN_FINDINGS（11 条，逐条定位）
macOS 静态加密                        BLOCKED_PLATFORM
```
