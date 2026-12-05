# Release

## Release truth

A successful local build is **not** a release.

A release is complete only when GitHub contains the published assets and the workflow has downloaded them back, verified them and replayed installation/smoke from the downloaded files.

## Release channels

Chengzhu has two independent public channels:

```text
Stable
Prerelease / Beta
```

Rules:

- a stable SemVer such as `1.4.2` publishes as a normal GitHub Release and may become `Latest`;
- a SemVer prerelease such as `2.0.0-beta.1` publishes with `prerelease=true` and `latest=false`;
- publishing a Beta must never replace the current stable `/releases/latest`;
- a Beta uses the same exact-SHA, clean-install, SHA256, download-back and provenance gates as stable;
- a public Beta proves productization engineering, not real-user value or PMF.

Current channel truth:

```text
Stable Latest = v1.4.2
Conversation Beta Published = v2.0.0-beta.3
Published Beta tag/source SHA = b0cbfb628a5fc224c571288b92576992fa25dc77
V2_BETA_PRERELEASE_PUBLISHED = TRUE
Stable v2 = NOT CLAIMED
REAL_USER_VALIDATED = FALSE
PMF_PROVEN = FALSE
```

Published beta.3 provenance is recorded in `docs/releases/V2_0_0_BETA_3_PUBLICATION_PROVENANCE.md`. The original publish run completed the release-critical build, clean-install, draft download-back, downloaded-install smoke, prerelease-channel and tag/source checks before failing in a **post-publish evidence-enrichment step**: PowerShell could not assign new properties directly to a `ConvertFrom-Json` PSCustomObject. The public beta.3 Release itself is valid and independently rechecked; the workflow defect is fixed separately and guarded by a PR-stage regression.

The generic publisher is `.github/workflows/publish-current-version-on-green-main.yml`. It reads the version from the exact green main SHA and dispatches `release.yml` against that immutable SHA. Historical version-specific publishers may remain for release provenance; they must no-op when the current version does not match their pinned version.

Two additional fail-closed controls apply before dispatch:

- **current-main guard**: the green CI `head_sha` must still equal the current `main` tip. A stale green main SHA is reproducible, but it is not eligible to publish an unpublished version after main has advanced.
- **explicit release hold**: while `.github/RELEASE_HOLD` exists in the green source SHA, the generic publisher must no-op. Removing the hold creates a new main SHA which must pass CI again before release dispatch.

Use the hold for a confirmed release-blocking issue discovered after a release candidate version has already landed on main. Do not bypass it by manually dispatching an older SHA.


## Windows artifacts

| File | Purpose |
|---|---|
| `Chengzhu-Setup-x64.exe` | per-user NSIS installer |
| `Chengzhu-Portable-x64.zip` | portable app |
| `SHA256SUMS.txt` | checksums |
| `LICENSE.txt` | root MIT license |
| `THIRD_PARTY_NOTICES.md` | third-party licensing |
| `RELEASE_NOTES_vX.Y.Z.md` | version-specific release notes |
| `RELEASE_AUTHORIZATION.json` | channel authorization audit: Beta = not required; Stable v2+ = verified human Stable-review GO |

Target machines do not require Python, Node, npm or pip.

## Stable v2+ publication authorization

Stable major version 2 and later is **never** auto-published merely because a version bump reached green `main`.

The enforced path is:

```text
authorized real pilot
→ frozen Stable evaluator PASS
→ stable-review-handoff
→ explicit human review of every release check
→ GO decision bound to exact candidate SHA + stable version
→ privacy-minimized authorization token
→ manual Release workflow
→ authorization recheck
→ build / clean-install / download-back / tag-source verification
→ Stable publish
```

The generic publisher explicitly no-ops for unpublished Stable v2+ versions. Manual `release.yml` publication must provide `stable_review_authorization_b64`; the workflow validates it with `scripts/verify_stable_release_authorization.py` and writes `RELEASE_AUTHORIZATION.json` into the release evidence/assets. A tag-push path cannot bypass this requirement.

Generate the decision only after a PASS handoff and on the exact clean candidate checkout:

```bash
python scripts/v2_stable_release_review_decision.py init \
  --handoff-dir <stable-handoff> \
  --candidate-source-sha <40-char-sha> \
  --candidate-version 2.0.0 \
  --out stable-release-review.draft.json

# Human reviewer edits every check to PASS/FAIL and supplies non-sensitive evidence_ref.

python scripts/v2_stable_release_review_decision.py finalize \
  --handoff-dir <stable-handoff> \
  --draft stable-release-review.draft.json \
  --out-dir stable-release-review-decision
```

Only a fully reviewed GO emits `stable-release-authorization.b64`. A NO_GO decision never emits a usable release token.

Important truth boundary:

```text
HUMAN_RELEASE_REVIEW_GO != V2_STABLE_RELEASE
AUTHORIZATION_TOKEN != PUBLICATION
STABLE_WORKFLOW_SUCCESS + PUBLIC TAG/ASSETS = RELEASE FACT
PMF_PROVEN remains separate
```

The authorization mechanism prevents accidental/process bypass. It does not cryptographically prove reviewer identity, real-world authorization, participant consent, or reviewer independence; those remain explicit human evidence boundaries.

## Release pipeline

`.github/workflows/release.yml` is the authoritative package/release gate.

Required path:

1. pin the exact CI-proven source SHA and checkout that SHA;
2. Python / Node setup;
3. backend tests + strict eval;
4. version consistency;
5. license gate;
6. frontend typecheck/unit/build;
7. desktop unit tests;
8. build backend sidecar in clean venv;
9. packaged sidecar smoke for both stable Interview and Conversation Beta API loop;
10. build installer + portable;
11. capture packaged runtime UI evidence;
12. clean installer replay on a fresh Windows runner;
13. installed-layout smoke;
14. collect assets + SHA256;
15. create draft GitHub Release with the tag explicitly targeted at the same source SHA used for the binaries;
16. verify public tag SHA = binary source SHA, then download assets back from GitHub;
17. verify SHA256 on downloaded assets;
18. reinstall the downloaded installer;
19. rerun packaged smoke from downloaded/installed files;
20. re-check tag SHA = binary source SHA and publish the verified Release;
21. enrich and upload the post-publish verification JSON without changing the release itself.

A failing clean-install, download-back or source/tag provenance gate is a release failure. A failure **after** publication must be classified by step: do not automatically treat an already-published artifact as corrupt when the failed step only writes evidence metadata. The public tag, release channel, target SHA and downloadable assets must be independently re-verified before deciding whether to withdraw or republish.

### Conversation packaged UI evidence visibility

Conversation Beta captures from `frontend/scripts/capture-v20-conversation-packaged-evidence.mjs` use the built Windows backend sidecar and built `frontend-dist`. They are **packaged web-runtime screenshots**, not proof of native Electron window ergonomics or human visual acceptance.

Before every Home / Space / Prepare / Live / Sessions / History screenshot, the harness must assert that no `aria-modal` dialog or full-screen dimming backdrop obstructs the surface. If the Interview model drawer or any other blocking dialog appears, save a clearly marked `-BLOCKED.png` diagnostic and **fail** the evidence gate. A screenshot+SHA256 of an obscured page is not acceptable UI evidence.

The Conversation Beta local deterministic runtime must be accessible with no Interview model API key; Interview's first-run model-setup nudge cannot automatically hijack Conversation routes. The manifest explicitly records `surface_visibility = UNOBSTRUCTED_BY_MODAL` and `human_visual_acceptance = false`. Native Windows interactive visual acceptance remains a separate real-desktop evidence gate.


### Conversation packaged UI evidence visibility

Conversation Beta captures from `frontend/scripts/capture-v20-conversation-packaged-evidence.mjs` use the built Windows backend sidecar and built `frontend-dist`. They are **packaged web-runtime screenshots**, not proof of native Electron window ergonomics or human visual acceptance.

Before every Home / Space / Prepare / Live / Sessions / History screenshot, the harness must assert that no `aria-modal` dialog or full-screen dimming backdrop obstructs the surface. If the Interview model drawer or any other blocking dialog appears, save a clearly marked `-BLOCKED.png` diagnostic and **fail** the evidence gate. A screenshot+SHA256 of an obscured page is not acceptable UI evidence.

The Conversation Beta local deterministic runtime must be accessible with no Interview model API key; Interview's first-run model-setup nudge cannot automatically hijack Conversation routes. The manifest explicitly records `surface_visibility = UNOBSTRUCTED_BY_MODAL` and `human_visual_acceptance = false`. Native Windows interactive visual acceptance remains a separate real-desktop evidence gate.


## Conversation Beta packaged evidence

A future stable v2 release must prove Conversation on the same packaged artifacts, not only Interview.

Required packaged-sidecar contract:

```text
Space → Preflight → Start → Guidance → Human Label
→ End → Session Outcome → Evaluation Export
→ Sidecar Restart → Feedback/History Persistence
```

Required packaged UI surfaces:

```text
Conversation Home
Space
Prepare
Preflight
Live + Frozen Session Pulse
Guidance + local human label
Continue
Conversation History
390px Prepare
```

Preferred evidence is the real packaged Electron BrowserWindow. On hosted runners where BrowserWindow capture is blocked by the environment, a fallback may use the **packaged sidecar + packaged frontend bundle** in Chromium, but its manifest must say `BLOCKED_HOSTED_RUNNER`; it is not Electron proof.

Current evidence gates are at least 45 total BrowserWindow captures or 38 packaged-fallback captures because existing Interview evidence remains in the same manifest. The number is an engineering gate, not a product page-count promise.

Conversation human/dogfood labels are local evaluation evidence. They do not change Decision/Commitment truth and do not prove PMF.

## NSIS hosted-runner reliability

Hosted Windows runners can occasionally fail before target files are written.

A bounded retry is allowed only when:

- every attempt uses a fresh target directory;
- exit codes are recorded;
- the gate still requires a real successful install;
- installed resources must exist;
- packaged smoke must then pass.

Retry must never become “ignore installer failure”.

## Version consistency

Before release, all version-bearing surfaces must agree. The version may be stable (`X.Y.Z`) or prerelease (`X.Y.Z-<label>`); release notes must use the exact same version string.



```text
frontend/package.json
frontend/package-lock.json
desktop/package.json
desktop/package-lock.json
backend/sidecar.py APP_VERSION
docs/RELEASE_NOTES_vX.Y.Z.md
```

Never hardcode the release checklist to an old version number.

## Exact source / tag provenance

The release must be reproducible from one immutable commit:

```text
main CI head SHA
==
Release checkout SHA
==
installer / portable source SHA
==
public tag SHA
```

For automated publishing, the exact CI-proven product commit is passed to `release.yml` as `source_sha`. The Release workflow checks out that SHA, exports it as `CHENGZHU_RELEASE_SOURCE_SHA`, creates the tag using an explicit `--target`, and checks the tag again before download-back and before final publish.

**Workflow-definition SHA and product-source SHA are not always the same thing.** If a release-engineering-only fix lands after a product candidate was already proven, it is valid to dispatch the **new workflow definition from latest main** while still setting `source_sha` to the earlier immutable product candidate. In that case:

```text
workflow definition = latest main with release fix
checkout / binaries / tag = exact product source_sha
```

The public tag must match the **product source SHA**, not the later workflow-fix commit. Never rebuild or retag from a moving `main` just to absorb release-script changes unless product source is intentionally being revved and re-proven.

Do not create a release tag from a moving `main` branch after a long package build. A release where the tag points to newer source than the binary build is not a valid reproducible release, even if both commits individually pass CI.

## Conversation Beta packaged evidence

Conversation v2 shares the same signed/unsigned Windows package and release pipeline as Interview. It does **not** get a second installer or a second release truth model.

Every release candidate that includes Conversation runtime must prove both layers:

1. **packaged sidecar truth**
   - latest `product.db` schema applies inside the built sidecar;
   - create Conversation Space / Session through the real packaged API;
   - Preflight is unblocked for a safe Notes-only/Local policy;
   - Session Pack has a digest;
   - reviewed Decision survives Continue;
   - Space / History / reviewed truth survive packaged-sidecar restart.

2. **packaged UI truth**
   - use the packaged backend executable and packaged `frontend-dist`, not source-tree dev servers;
   - capture Conversation Home;
   - Space;
   - Prepare;
   - Live Session Pulse;
   - Sessions / Continue entry;
   - Conversation-only History;
   - write screenshot SHA256 plus frozen Pack digest into an evidence manifest.

The release workflow runs:

```text
frontend/scripts/capture-v20-conversation-packaged-evidence.mjs
```

and uploads its output under:

```text
artifacts/release-evidence/v<version>/conversation-beta/
```

A green PR Release workflow proves a **Conversation Beta packaged runtime candidate** only.

It does not by itself prove:

```text
V2_PRODUCTIZED_RELEASE = TRUE
REAL_USER_VALIDATED = TRUE
PMF_PROVEN = TRUE
```

Stable v2 release still requires merge → green main CI → exact-source Release build → installer/portable hashes → clean-install replay → draft Release → download-back verification → exact tag/source provenance → publish.

## Before merge

Required:

- PR CI green;
- PR Release preflight green;
- functional Playwright green;
- visual regression green;
- accessibility/e2e smoke green;
- strict Intelligence eval green;
- packaged smoke green;
- migration/integrity gates green;
- Reality Report reflects actual repository facts.

## After merge

Required:

- the chosen product source SHA has green CI / release evidence;
- the workflow definition used to publish is itself from a reviewed/green release-engineering revision;
- publisher receives the immutable product `source_sha`, not an implicit moving `main`;
- public tag resolves to the exact SHA used to build the release binaries;
- GitHub Release exists;
- expected assets exist;
- release download-back verification succeeds;
- prerelease/stable channel flags are rechecked after publish.

Only after this may a **stable-channel** version become Current Stable. A prerelease that passes the same gate becomes a verified public Beta, remains `prerelease=true`, and must not become GitHub Latest.

## Evidence boundary

Engineering/release evidence can support:

```text
ENGINEERING_COMPLETE
RELEASE_READY
PRODUCT_VALIDATION_INFRA_COMPLETE
V2_CONVERSATION_PACKAGED_RUNTIME_PROVEN
```

For Conversation, packaged smoke now proves the real packaged sidecar can execute:
Space → Session → Preflight → frozen Pack → reviewed truth → SILENT → Continue → review-only DraftAction → History.

This still does **not** mean `V2_PRODUCTIZED_RELEASE=TRUE` unless a v2 stable release itself completes the installer/portable/download-back/provenance gates and is intentionally published.

It cannot by itself support:

```text
PMF_PROVEN
REAL_INTERVIEW_TRANSFER_PROVEN
REAL_CONVERSATION_VALUE_PROVEN
REAL_USER_VALIDATION_COMPLETE
```

Real-user evidence remains separate.

## External items

Not required for unsigned Windows engineering release:

- code signing certificate;
- macOS signing / notarization;
- public Human Coach relay;
- paid-provider field matrix;
- native multi-monitor Overlay proof on an interactive desktop;
- real longitudinal participants;
- real multi-hour human sessions.

Unsigned Windows releases must state the SmartScreen limitation.


## v2.0.0-beta.2 published checkpoint

Public release verification on 2026-10-09:

```text
tag = v2.0.0-beta.2
source/tag SHA = cac605edf413ec248babf02ea9f73da708d156f8
draft = false
prerelease = true
Stable Latest = v1.4.2
assets = 6 uploaded
download-back SHA256 = PASS
downloaded installer replay = PASS
downloaded packaged smoke = PASS
```

Release run `37871601889` successfully published the prerelease and verified channel/tag provenance, then failed only while enriching the local `download-back-verification.json` with two new PSCustomObject properties. That post-publish artifact-write defect does not negate the already-public GitHub release, but the workflow must be fixed so future successful publications also end with a green job.
