# At-Rest Coverage — Decision Record (PRIV-5)

Status: **PROPOSED — awaiting product-owner decision**
Date: 2026-12-05
Scope: which local stores are protected, which are not, and what it would take to change that.
Related: `docs/privacy/PRIVACY_AND_POLICY.md`, `backend/services/privacy/at_rest.py`,
`backend/services/privacy/exposure.py`, `reports/CHENGZHU_V2_PRIVACY_POLICY_AUDIT.md`.

This record exists because the code and the user-facing copy disagreed once already
(`LOCAL_DATA_COPY` claimed resume text was plaintext after #163 had sealed it). The rule
going forward: **coverage is a written decision, and the self-check reports the truth
against it** — not a promise in prose.

---

## 1. What is true today (measured, not intended)

| Store | Protection | Verifiable how |
| --- | --- | --- |
| Uploaded resume files (`resume_uploads/*`) | DPAPI (`CZHDPAPI1` envelope), Windows only | `exposure._uploads()` |
| `resume_entries.resume_summary` / `preview` | DPAPI per column | `exposure._resume_rows()` per-field status |
| Goal / JD / company, session transcripts, facts, stories, knowledge base, FTS index | **plaintext SQLite** | `exposure._databases()` + per-store absence of envelopes |
| `config.json` (including provider API keys) | **plaintext** | not yet reported by the self-check |
| Logs, exports, backups, crash dumps | **plaintext** | not yet reported |

`at_rest.status()` publishes `asset_policy` (`REQUIRED_PROTECTION` / `BEST_EFFORT_PROTECTION`)
and the process-wide failure counter, so the report and the code cannot drift silently again.

## 2. Threat model

In scope:

1. A copy of the data directory taken by a sync client, a backup tool, or a support bundle.
2. A stolen disk where full-disk encryption is off or the machine is unlocked at boot.
3. Another Windows user account on the same machine.
4. A second machine after "copy the profile over".

Explicitly **out of scope** (and must stay out of the copy):

- A process already running as the same user — it can call `CryptUnprotectData` too.
- A compromised OS account, admin-level malware, or a keylogger.
- Anything that would require us to claim "undetectable" or to help evade invigilation.

## 3. Constraints that decide the answer

- **Search must keep working.** FTS5 indexes terms in plaintext; encrypting only the text
  columns leaves the terms readable in the index. Any field-level scheme must therefore
  accept "searchable = readable" or move the whole database into one encrypted container.
- **DPAPI is per user, per machine.** Sealed blobs cannot be opened after copying the profile
  to another machine or another Windows account. That is the point for threat 1–4, but it is a
  behaviour change for "move my data to a new laptop" that has to be a product decision.
- **No custom cryptography.** Only DPAPI or a maintained AEAD/database encryption library.
- **Every step needs a migration and a rollback.** Users already have plaintext rows.
- **Startup latency and packaged size matter.** The sidecar must stay under the boot budget.

## 4. Options

| # | Option | Protects | Breaks / costs | Verdict |
| --- | --- | --- | --- | --- |
| A | Per-field DPAPI on every text column (the pattern already used for resume text) | values at rest | FTS terms remain plaintext; every read/write path needs a seal/open wrapper; search degrades to "decrypt then filter" | Only for small, non-searched fields (API keys, maybe goal titles) |
| B | SQLCipher (or equivalent) for the private stores, key wrapped by DPAPI | whole file including FTS | new dependency; `PRAGMA key` per connection; migration = open plaintext → `ATTACH` encrypted → copy → swap; larger installer; must verify packaged runtime | **Recommended** for product/intelligence/knowledge stores |
| C | Windows Credential Manager for provider API keys | keys | tiny scope, no search impact; still Windows-only | **Do first**: cheap, real, reversible |
| D | Rely on BitLocker + say so | disk loss only | no protection against copies or other accounts | Keep as the honest fallback, not as a claim |

## 5. Proposed sequence (each step shippable and revertible)

1. **API keys → DPAPI or Credential Manager** (option C). `config.json` keeps non-secret
   settings; keys move to a sealed blob with the same dual-read pattern as resume text
   (plaintext still readable, sealed on next write). Self-check gains a `config_secrets` row.
2. **SQLCipher for the stores that hold personal content** (option B): `product.db`,
   `intelligence.db`, `knowledge.db`. Migration runs once with a backup copy, is resumable, and
   leaves the plaintext file renamed rather than deleted until the user's next successful start.
3. **FTS**: inside the encrypted container, so nothing extra is needed — and the "searchable"
   promise stops being a leak.
4. **Logs / exports / backups**: document them in the self-check as plaintext, with a
   "delete after export" affordance; do not encrypt the export the user asked for.
5. **Copy**: only after 1–3 ship. Never "fully encrypted"; say which stores are covered.

## 6. Rollback and recovery rules

- Dual-read stays forever: a sealed value and a plaintext value must both be readable, so a
  downgrade or a partial migration never loses data.
- Migration writes a `.bak` of the original file before swapping; if the new file fails to open,
  the launcher falls back to the backup and reports it, rather than starting empty.
- Key material never lives inside the encrypted file. Losing DPAPI access means "cannot open",
  which the app must say plainly instead of pretending the store is empty.

## 7. Decisions required from the product owner

1. Is "copy my profile to another machine" a supported flow? If yes, option B needs an explicit
   export/import path (re-seal), and that has to be in the same release.
2. Acceptable startup cost for opening an encrypted database (measured locally, not guessed).
3. Do we ship encryption as opt-in or always-on for new profiles?
4. Are goals and transcripts allowed to be unsearchable across sessions if that is what it takes?

## 8. What this record deliberately does not do

- It does not claim current coverage beyond §1.
- It does not pick option A as a shortcut that would make the self-check greener while leaving
  FTS terms readable.
- It does not encrypt user-requested exports: an export the user asked for is theirs.
