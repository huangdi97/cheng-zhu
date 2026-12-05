# Chengzhu v2 Stable Promotion Evidence Gate
## From public beta.5 to stable-review eligibility

**Status**: CANONICAL ACCEPTANCE POLICY  
**Scope**: Project Sync + Design Review first  
**Important**: PASS does not publish a stable release and does not prove PMF.

---

## 1. Why a separate gate is required

beta.5 already proves:

- public downloadable prerelease;
- exact-SHA release provenance;
- packaged Windows runtime;
- clean-install / download-back evidence;
- Conversation UI/runtime engineering closure.

Those facts cannot answer:

- are proactive opportunities correct often enough?
- is interruption regret acceptably low?
- is silence useful?
- does cross-session continuity reduce cognitive load?
- do users actually keep reusing the same Space?

Stable promotion therefore needs product evidence that CI cannot produce.

---

## 2. Gate layers

```text
Layer A — Engineering/release evidence
Layer B — Authorized real-use pilot
Layer C — Human-labeled quality metrics
Layer D — Stable release review
```

This evaluator covers **B + C** only.

Passing it returns:

```text
PRODUCT_EVIDENCE_READY_FOR_STABLE_RELEASE_REVIEW
```

It never returns:

```text
V2_STABLE_RELEASE = TRUE
PMF_PROVEN = TRUE
```

---

## 3. Pilot floor

Both launch-wedge profiles must independently satisfy:

### Project Sync
- distinct users >= 5
- real sessions >= 20
- cross-session Spaces (same Space + same pseudonymous user_ref + >=3 authorized Sessions) >= 3

### Design Review
- distinct users >= 5
- real sessions >= 20
- cross-session Spaces (same Space + same pseudonymous user_ref + >=3 authorized Sessions) >= 3

These are **release acceptance floors**, not scientific population estimates.

Synthetic, CI, mock and Dry Run sessions do not count.

---

## 4. Human-label thresholds

| Metric | Gate | Minimum labeled n | Stable-eligible label source |
| --- | ---: | ---: | --- |
| Opportunity Precision | >= 0.80 | 30 | self-report or independent review |
| Interruption Regret | <= 0.15 | 30 | local explicit self-report |
| Source Attribution Accuracy | >= 0.95 | 30 | independent human review |
| Recall Precision | >= 0.90 | 20 | independent human review |
| Useful Silence Rate | >= 0.80 | 30 | self-report or independent review |
| Direct Question Precision | >= 0.90 | 20 | independent human review |
| Direct Question Recall | >= 0.85 | 20 | independent human review |
| Decision/Commitment State Precision | >= 0.90 | 30 | independent human review |
| Continue Write-back Accuracy | >= 0.95 | 20 | independent human review |
| Mean Cognitive Load Delta | <= -0.25 | 15 | local explicit self-report |
| Space Reuse Intent Rate | >= 0.70 | 15 | local explicit self-report |

A metric below its sample floor is failure, not “N/A but okay”. Sample size and threshold are computed only from that metric's frozen `allowed_label_sources`; `UNSPECIFIED` rows and disallowed sources are ignored for Stable promotion even when the overall aggregate looks good.

Thresholds and metric populations are frozen in:

`docs/evals/V2_CONVERSATION_STABLE_PROMOTION_POLICY.json`

Current repository evaluator policy = `v2.0-R1-stable-promotion-7`. Numerical quality thresholds, every `min_n` number, and the profile floors (5 users / 20 Sessions / 3 cross-session Spaces per launch profile) are unchanged from policy v6. v5 fixed the >=3-Session cross-session floor, v6 froze `UNIQUE_EVENT_PER_METRIC`, and v7 closes the remaining longitudinal-cohort ambiguity: one qualifying Conversation Space must bind to exactly one pseudonymous `user_ref` and contain >=3 authorized Sessions for that same user. A mixed-user Space fails cohort integrity and cannot count as continuity. Published beta.6 remains immutable and correctly contains policy v6; policy v7 is post-beta.6 source truth until a later release is explicitly justified. Thresholds/floors must not be lowered, and sample/cohort populations must not be broadened after seeing a failing pilot merely to create a PASS.

---

## 5. Required attestations

The local pilot manifest must attest:

- AUTHORIZED_REAL_USE;
- NO_SYNTHETIC_ROWS_IN_HUMAN_EVAL;
- RAW_LABELS_KEPT_LOCAL;
- NO_CRITICAL_PRIVACY_INCIDENT;
- NO_KNOWN_DATA_LOSS.

Critical incidents must equal zero.

Policy v5 continues to require manifest contract `v2.0-R1-pilot-cohort-2`. Instead of hand-entering `distinct_users / sessions / cross_session_spaces`, each required profile enumerates authorized real sessions:

```json
{
  "session_id": "cv_...",
  "space_id": "cs_...",
  "user_ref": "local-pseudonym-01"
}
```

The evaluator derives all three profile-floor counts from those rows. `user_ref` must be a stable **local pseudonym**, not a name/email and not a claim that Chengzhu verified identity. `AUTHORIZED_REAL_USE` remains the user/operator attestation that these rows actually came from authorized real conversations.

This remains a local/user-operated attestation boundary; the script does not verify human identity.

---

## 5.1 Pilot feedback evidence bridge

beta.3 之后的源码 runtime 增加了本机显式 feedback bridge，但它只减少真实 pilot 的采集摩擦，不降低本 Gate 的独立证据要求：

```text
Continue self-report
→ local conversation_human_feedback
→ explicit feedback exporter
→ human-eval aggregate
```

同时 AI_EXTRACTED item 在 schema v10 起冻结 immutable prediction snapshot，防止 Continue review 后的 state/type 被反向当成模型 prediction。

以下仍然不成立：

```text
SELF_USER feedback row == verified external user
USED / PINNED == useful
DISMISSED == wrong
reviewed final state == original prediction
human-report == authorized real pilot manifest
```

Stable review 仍必须同时有 authorized pilot manifest、足够的独立 human labels、零 critical incident，并满足 frozen policy thresholds。

## 5.2 Direct Question provenance gate

schema v11 closes the remaining Direct Question evaluation-replay gap.

```text
final transcript
→ freeze detector decision + detector_version + AI-assistance eligibility at capture time
→ only eligible=true rows enter the review population
→ label seed preserves predicted=true / false
→ independent reviewer supplies actual=true / false
→ human eval computes precision + recall
```

Stable review accepts Direct Question Precision / Recall only from `INDEPENDENT_HUMAN_REVIEW`. A versioned snapshot with `eligible=false` is explicitly outside the metric population (for example automatic transcript guidance was disabled by AI_LIMITED / AI_FORBIDDEN); it is not an evaluation failure. A transcript without a capture-time versioned prediction is `prediction_unavailable` and contributes to neither metric.

The following are explicitly forbidden:

```text
re-run current detector on old transcript
infer all negative predictions from absence of a Guidance event
replace missing predicted with reviewer actual
silently mix detector versions without preserving row-level provenance
```

This makes historical metrics reproducible when the detector evolves; it does not make the detector scientifically validated and does not change the real-user / PMF boundary.

## 6. Tooling

### Recommended

Use `scripts/v2_conversation_pilot_workspace.py` and the Real Pilot Runbook for end-to-end operator execution.

### Low-level / audit path

1. Export local label seed.
2. Human reviewers label real sessions.
3. Aggregate:

```bash
python scripts/v2_conversation_human_eval.py labels.jsonl --out human-report.json
```

4. Generate a **draft** pilot manifest from exact local Session ids plus operator-supplied pseudonymous user refs:

```bash
python scripts/v2_conversation_pilot_manifest.py \
  --db <CHENGZHU_HOME>/data/product.db \
  --session cv_project_01=pilot-user-01 \
  --session cv_design_01=pilot-user-02 \
  --out pilot-manifest.draft.json
```

The draft deliberately cannot satisfy this gate. Review it locally, then rerun with the same authorized Session mapping plus `--finalize`, explicit `--critical-incidents`, and **all five** required `--attest` values.

The builder revalidates from `product.db`:

- `ENDED` status;
- Project Sync / Design Review launch profile;
- Session consent acknowledgement;
- matching Frozen Session Pack;
- exact Session → Space / Profile mapping;
- timezone-aware Session period.

It derives the operator progress summary using the same canonical policy-v5 cross-session rule: one Space counts only with **at least 3 selected authorized Sessions**. It does not verify human identity, real-world authorization, participant consent or PMF.

The static template `docs/evals/v2_conversation_real_pilot_manifest.template.json` is also fail-closed by default and should be treated as structure documentation, not a pre-attested manifest.

5. Evaluate:

```bash
python scripts/v2_conversation_stable_readiness.py \
  human-report.json \
  real-pilot.json \
  --out stable-readiness.json \
  --markdown-out stable-readiness.md
```

`NO_GO` exits non-zero.

---

## 7. What happens after PASS

PASS allows a **stable release review**.

A separate release decision still checks:

- current main CI;
- current packaged evidence;
- current installer/portable hashes;
- clean install;
- code-signing policy;
- known critical bugs;
- privacy/security incidents;
- release notes/public truth;
- rollback plan.

Stable release is a human product/release decision, not a metric script side effect.

---

## 8. PMF boundary

Even stable release does not prove PMF.

PMF needs longer-horizon evidence such as:

- repeat use beyond pilot;
- retention;
- willingness to rely on Chengzhu in important real conversations;
- willingness to pay / organizational adoption where applicable;
- durable value after novelty fades.

This gate intentionally does not model those as a boolean.
