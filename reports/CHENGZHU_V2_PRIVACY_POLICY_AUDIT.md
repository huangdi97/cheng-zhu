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

## 5. 已修复：用户可见隐私文案与代码行为不一致（P1）

修复前 `frontend/src/lib/privacyCopy.ts` 说「简历文本…仍以明文 SQLite 保存」，
而 `backend/services/storage/resume_history.py` 在 **PR #163 之后**已对
`resume_summary` 与 `preview` 两列调用 `_seal()` → `at_rest.protect_text()`，
即 **简历文本在 Windows 上已被 DPAPI 加密**。用户被告知的保护比实际更弱，
而真正需要说清楚的那句（哪些东西还是明文）被埋掉了。

修复后：

```
上传的原始简历文件与解析出的简历文本由当前 Windows 账户加密保护（DPAPI）；
求职目标、对话记录、事实与知识库仍以明文 SQLite 保存在本机数据目录，不做云端同步。
建议开启系统磁盘加密（BitLocker / FileVault）。
```

`privacyCopy.test.ts` 相应加强（不是放宽）：要求文案包含 `DPAPI`、提到「简历文本」且
同一分句内出现「加密」、**不得**出现「简历文本…明文」、仍必须出现「明文」与「知识库」、
仍必须提到 BitLocker/FileVault。渲染处 `PolicyPrivacySection.tsx` 未改动。

视觉基线无需重生成：改文案后的 PR CI 中 `e2e-visual` 为 **success**
（`settings-general-linux.png` 未捕获该段文字），因此没有出现「改文案→基线红」的连带问题。
---

## 6. Phase C — Policy & Consent 审计（C1–C8 已修复，C9–C11 保留）

审计方式是只读代码追踪 + 每条定位到 `file:line`；修复后由 `backend/tests/test_intelligence_policy.py`
（17 例，含 9 个新增）与 `test_r2_coach.py`（13 例，含 1 个新增）守护。

### 6.1 已修复（每一条都对应一个会失败的回归）

| # | 修复前 | 修复后 | 回归测试 |
| --- | --- | --- | --- |
| C1 | `resolve_policy_mode` 未知值 → `AI_ALLOWED`（最宽松） | 未知值 → `AI_LIMITED`；只有**未设置**才回落产品默认 `AI_ALLOWED` | `test_unknown_policy_mode_is_conservative_not_permissive`、`test_unset_policy_mode_follows_the_product_default` |
| C2 | 自动作答闸门读 cfg，不读冻结 Pack | `auto_answer_allowed_live()`：冻结 Pack 权威；cfg 只对未冻结会话生效（2s 缓存，partial ASR 不放大查询） | `test_auto_answer_follows_the_frozen_pack_not_the_config`、`test_unfrozen_session_still_uses_the_config` |
| C3 | `/pack/freeze` 存任意字符串 | 存的一律是四档之一（`resolve_policy_mode(...).value`），freeze 与 ephemeral 两条写入路径都归一化 | `test_stored_policy_is_always_one_of_the_four_modes` |
| C4 | 实时答案闸门 `except: pass`（fail-open） | 策略层异常 → 拒绝生成 + 广播原因 + 跳过该 seq | 现有 worker/策略套件 + 人工审阅该分支 |
| C5 | 冻结 Pack 读取失败 → 静默降级为 cfg 策略 | 降级副本带 `pack_read_failed`，`live_guidance_allowed_for_pack` / 自动作答一律拒绝 | `test_resolve_live_pack_marks_a_storage_failure`、`test_unreadable_pack_blocks_live_guidance_instead_of_widening_it` |
| C6 | Coach `state` 只验 token，不复检策略 | `_policy_guard()` 独立于限流，`state` 也过；策略收紧到 HUMAN_FORBIDDEN 后立即 403 | `test_state_endpoint_rechecks_policy_after_it_is_tightened` |
| C7 | `/coach` 挂在主 app 但不需 app token | `/coach` 加入 `_AUTH_PROTECTED_PREFIXES`：教练 token 是第二把锁，不是唯一一把 | `test_coach_helper_routes_need_the_app_token_as_well` |
| C8 | `AI_LIMITED`「不许自动作答」在 Pack 侧从未执行 | 由 C2 修复覆盖：Pack=AI_LIMITED 时 `AUTO_ANSWER_MODES` 不含它 | `test_auto_answer_follows_the_frozen_pack_not_the_config`（AI_LIMITED 分支） |

### 6.2 保留未改（保守方向或纯观察，理由明确）

| # | 方向 | 事实 | 为什么不改 |
| --- | --- | --- | --- |
| C9 | CONSERVATIVE | 屏幕解题闸门读 cfg 且要求 `AI_ALLOWED/EXPECTED`，忽略 Pack 的 `screen_context_policy`（`api/assist/routes.py:33-43`） | 偏严的一侧：拒绝多于允许。改成读 Pack 会放宽当前行为，属于产品判断，需要所有者确认「AI_LIMITED 下屏幕上下文是否可用」 |
| C10 | CONSERVATIVE | `/assist/start`、`/assist/capture-server-screen` 无策略检查（只捕获、不生成；生成在下游被拦） | 目前不产生 AI 输出；加检查会改变「开始会话」的前置条件，与 C9 属同一决策 |
| C11 | 观察 | Pack 词表 `OFF/ON_REQUEST/ALLOWED` 与 Conversation `OFF/MANUAL/AUTO` 不同，跨词表会被归一化为默认值 | 涉及两套持久化词汇表的兼容迁移，需要 schema/迁移设计，不在本轮范围 |

### 6.3 剩余风险（诚实记录）

- C4 的 fail-closed 只在**生成答案**这一处生效：录音、转录、SILENT 判定不受影响，
  所以一次策略层故障的代价是「这一题没有答案」，不是「会话中断」。
- 2 秒策略缓存意味着冻结/收紧策略最多延迟 2 秒生效（同一次说话内即可生效）。
  这是为 partial ASR 频率做的取舍，已写在 `policy.py` 的常量注释里。
- 以上修复都只由**自动化**验证；真实会话中「策略被中途收紧」的体验尚未经真人确认（`BLOCKED_HUMAN`）。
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
文案与代码不一致（简历文本）           FIXED / AUTOMATED_VERIFIED（e2e-visual 未受影响）
Phase C 策略与同意闭包                 C1–C8 FIXED / AUTOMATED_VERIFIED；C9–C11 OPEN（保守/观察）
macOS 静态加密                        BLOCKED_PLATFORM
真实会话中的策略收紧体验               BLOCKED_HUMAN（未做真人验证，未代签）
```

证据位置：本节各条的回归测试名 → `backend/tests/test_intelligence_policy.py`、
`backend/tests/test_r2_coach.py`、`backend/tests/test_at_rest.py`、
`backend/tests/test_privacy_exposure.py`；运行结果 → `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §1、§9。
