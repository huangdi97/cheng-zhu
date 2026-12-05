# Chengzhu V2 — Intelligence Quality Report

Baseline: `1700342684666ff189c7066b5575ca9bdf208384`（`origin/main`），Windows 本机实测。
本文件只记录**本轮真实跑出来的数字**；没有跑的项目明确写 NOT_MEASURED，不引用、不推测门槛。

---

## 1. 冻结门槛（引用状态：未核验）

指令要求「优先沿用 Canonical 已冻结的性能门槛」。本轮**没有**完成 canonical 文档中门槛数值的
逐条取证（原因见 §5），因此本报告**不引用任何数值门槛**，也不针对门槛做 PASS/FAIL 判定。
下列评测只报告实际数值与既有断言是否通过。

---

## 2. Route / 问题理解（strict，非 alias-lenient）

命令（CI 同款，backend 目录）：

```bash
python -c "import sys, json; sys.path.insert(0, '.'); \
  from evals.runners.route_runner import run_route_eval, run_seven_turn; \
  r = run_route_eval(); s7 = run_seven_turn(); \
  print(json.dumps({'exact': r['route_accuracy_exact'], 'semantic': r['route_accuracy_semantic'], \
                    'seven_exact': s7['route_accuracy_exact'], 'unsupported_blocked': r['unsupported_claim_rate']}))"
```

实际输出：

```json
{"exact": 1.0, "semantic": 1.0, "seven_exact": 1.0, "unsupported_blocked": 1.0}
```

CI 内置断言（`route_accuracy_exact >= 0.9`、`seven_turn exact >= 0.85`、
`unsupported_claim_rate >= 0.95`）在本轮数值下成立。

解读边界：

- 这是**确定性路由/分类评测**，不是 LLM 生成质量评测；`exact` 使用严格标签匹配。
- `unsupported_blocked = 1.0` 表示在没有个人证据时不生成「支持性结论」，与
  `AI Candidate != Confirmed Fact` 的产品不变量方向一致，但**不证明**模型在真实对话里也如此。

---

## 3. R2 mandatory eval

命令：`python -m evals.r2_eval --check`（backend 目录）→ **exit 0**。

实际关键字段：

```json
{
  "heldout_exact": 0.8333,
  "heldout_semantic": 0.8333,
  "failed_mandatory": [],
  "failed_heldout": [
    "v2-10:EXPERIENCE->KNOWLEDGE",
    "v2-12:EXPERIENCE_KNOWLEDGE->KNOWLEDGE",
    "v2-17:BEHAVIORAL->KNOWLEDGE",
    "v2-23:EXPERIENCE->KNOWLEDGE"
  ],
  "model_eval": {
    "status": "BLOCKED-EXTERNAL",
    "note": "no provider key (CHENGZHU_EVAL_API_KEY); real-provider quality/latency/cost not measured"
  },
  "elapsed_s": 1.72
}
```

结论：

- mandatory 集合全通过（`--check` 的判定依据），gate 为绿。
- heldout 有 4 例路由偏差，且**四例同一方向**：`EXPERIENCE*`/`BEHAVIORAL` → `KNOWLEDGE`。
  这是路由粒度问题（行为题/经历题被归到知识题），不是随机噪声；
  它会影响「Fast Cue 该给经历证据还是知识解释」的选择。
  本轮**未修复**（属于 intelligence core 语义，需按 D2 建立真实回归集后一起改），
  已作为可复现的已知偏差记录。
- 真实 provider 的质量/延迟/成本：**BLOCKED_EXTERNAL**（无 API key）。不得用模拟延迟充当真实 provider 性能。

---

## 4. 产品回路（真实浏览器，mock backend）

命令（frontend 目录，`CI=true`）：

```bash
node node_modules/playwright/cli.js test --config=playwright.config.mjs --grep-invert "@visual" --reporter=line
```

实际结果：**67 passed、3 skipped（1.8m）、exit 0**。

该套件覆盖的产品级行为（用例名逐条取自本次输出，说明「回路真的跑通了」而不只是组件存在）：

| 回路 | 代表用例 |
| --- | --- |
| Conversation 主循环 | `Prepare → Preflight → Live → Guidance → Continue is one real product loop` |
| Goal 生命周期 | `Goal editor controls outcome, priority and lifecycle without creating a second truth` |
| Guidance 车道 | `Live exposes explicit Talking Point and Delivery planner lanes` |
| SILENT 是一级决策 | `Manual Ask is source-aware and user speaking produces SILENT`、`SILENT polling never revives an older shown Guidance card` |
| 转录归属 | `Transcript mode uses Conversation-owned capture controls instead of Interview answering` |
| Human Coach 授权 | `HUMAN_ALLOWED exposes an explicit session-scoped Human Coach link with minimum default permissions` |
| 私有叠加层 | `PRIVATE_OVERLAY verifies Electron protection before start and restores baseline after end` |
| 复盘/写回 | `Continue exposes reviewed local write-back drafts without claiming connector execution`、`Review Queue never silently assigns unknown commitment owner to me` |
| 决策取代 | `Decision supersession is explicit, directional, and preserves the old Decision` |
| 检索边界 | `Conversation global search stays grounded in Space Session time and source` |
| Screen Context | `MANUAL Screen Context … never returns raw screenshot bytes`、`AUTO Screen Context requires explicit Live start and supports Off the record without raw image persistence` |
| 外部连接器 | `External Context stays fail-closed when catalog exists but no real adapter/account exists`；Calendar/Drive/GitHub/Gmail/ToDo/Local Markdown 各自的二次确认执行与 `ambiguous external outcome … cannot be retried` |
| 窗口适配 | `Conversation surfaces remain usable at 390px` |
| 本地 pilot 自报 | `Continue collects explicit local pilot self-report without claiming real-user validation` |

**边界**：这些用例使用 mock backend（CI 同款配置），证明的是**接线与状态机**，
不证明真实模型输出质量、真实 ASR 延迟或真实外部账号执行。

---

## 5. 未测量项（诚实清单）

| 项目 | 状态 | 原因 |
| --- | --- | --- |
| 真实 provider 质量/延迟/成本（含 p50/p95/p99、TTFUG、Fast Cue / Deep 首字延迟） | NOT_MEASURED | 无 `CHENGZHU_EVAL_API_KEY`；`r2_eval` 自报 BLOCKED-EXTERNAL |
| 真实 ASR partial/final 延迟、端到端 turn 延迟 | NOT_MEASURED | 需要真实音频输入与模型；本轮未做 Windows 音频链路测试 |
| 7-day / 30-session / 100-session synthetic continuity 回归 | NOT_RUN | 本轮时间预算用于 P0 收敛与回归取证 |
| 真实 5 用户 × 20 会话 pilot | BLOCKED_HUMAN | 需要真实参与者与授权；见 `CHENGZHU_V2_FINAL_REALITY_REPORT.md` |
| Canonical 冻结门槛数值逐条核对 | NOT_VERIFIED | `docs/canonical/*` 体量大，本轮审阅未完成（委派的文档盘点任务在 20 分钟内未收敛，已终止），故不引用 |

---

## 6. 结论

```
INTELLIGENCE_ROUTING (deterministic)   = PASS（exact 1.0 / seven-turn 1.0 / unsupported 1.0）
INTELLIGENCE_HELDOUT_ROUTING           = 0.8333（4 例同向偏差：EXPERIENCE/BEHAVIORAL → KNOWLEDGE，未修复）
INTELLIGENCE_MODEL_QUALITY             = BLOCKED_EXTERNAL（无 provider key，未测量）
PRODUCT_LOOP_WIRING (browser, mocked)  = PASS（67 passed）
PERFORMANCE / LATENCY                  = NOT_MEASURED
LONGITUDINAL_CONTINUITY                = NOT_RUN
REAL_USER_VALIDATION                   = BLOCKED_HUMAN
```
