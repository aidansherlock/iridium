# Stage 1 beta release checklist (0.11.0)

Prepared for review on October 31, 2026. **Nothing here has been published, no tester has been invited and no service has been purchased.** Each line names an owner placeholder; fill the names before the release meeting.

## Release artefact

- [x] Version reconciled: `iridium/__init__.py` and `pyproject.toml` both say **0.11.0**; the UI, `/api/status`, the feedback subject and `/overview` read it from one place.
- [x] `python make_release.py` writes `dist/iridium-0.11.0.zip` from an **allowlist** (source, static assets, docs, launchers, `.env.example`; never `.env`, `data/`, databases, backups, caches, screenshots) and prints a SHA-256 next to it in `dist/iridium-0.11.0.sha256`.
- [ ] Owner: run `make_release.py` on the release machine, record the checksum in the invitation email.
- [ ] Owner: platforms stated in the email: Windows 10+, macOS 12+ and Linux with Python 3.10 or newer; no compiled dependencies.

## Install and first run (tested in the QA container)

- [x] Fresh install: unzip, copy `.env.example` to `.env`, `python -m iridium serve`, open the printed address; the first-run dialog asks for bankroll, unit and books.
- [x] Upgrade: opening a v3 or v4 database writes `data/backups/pre-migrate-v{n}-{timestamp}.sqlite` **before** the schema changes; an interrupted migration leaves the file untouched (`test_upgrade_makes_backup_before_migration`, `test_interrupted_migration_is_all_or_nothing`).
- [x] Restore: stop Iridium, copy the backup over `data/iridium.sqlite`, start again (`docs/MIGRATION.md`).
- [ ] Owner: one tester per platform confirms the install steps in the email work verbatim.

## Data and keys

- [x] Default scan scope narrowed to **NBA, NFL** (2 leagues × 3 regions × 3 markets + 2 per league for scores = **22 credits per scan**); `SPORTS` in `.env` widens it.
- [x] The next scan's cost and the reserve are shown in Settings; a live scan that would breach `CREDITS_RESERVE` is refused with a 409 and the last valid board stays (`test_estimate_and_reserve_block_scan`).
- [x] Automation is off by default (`AUTO_RESCAN_MIN=0`); Settings shows its state.
- [ ] Owner: each tester uses **their own** The Odds API key and their own `.env`; no shared key is distributed. Testers' data stays on their machine; the demo dataset lives in the `demo` environment only.
- [ ] Owner: confirm with The Odds API terms (2026-08-31) that per-user keys for a local tool are within the terms; do not resell or redistribute raw data.

## Single-user, local only

- [x] The server binds to 127.0.0.1, checks Host and Origin, and requires the per-process token on every mutation. It is **not** a multi-user server and the documentation never presents it as one.
- [ ] Owner: the invitation says in one sentence that Iridium runs on the tester's computer and is not a hosted account.

## Operations during the beta

- [x] Upstream failure: the last valid observations are kept and shown stale with no stake; failed and empty feeds are reported differently (`test_retained_observations_on_provider_failure`).
- [x] Offline days: settlement catches up on the next scan or settle; unresolved bets show `awaiting_score` or `score_unavailable`; manual corrections are audited.
- [x] Diagnostics redact credentials and omit bankroll, stakes and profit; the Feedback button opens a mail draft with the version and the sanitized diagnostics and sends nothing itself.
- [ ] Owner: set `CONTACT_EMAIL` in the build's `.env.example` instructions (it is empty in the repository on purpose); verify the address receives mail before the first invitation.
- [ ] Owner: a weekly review of feedback and of `docs/qa/round10/` open items.

## Permissions and unresolved requirements

- [ ] Regulatory position for a **hosted** version (Stage 2): not assessed. Not placing bets is a product choice, not a compliance assurance.
- [ ] Data licence for central scanning (Stage 2): not negotiated.
- [ ] External AI explanations: off unless a tester sets `ANTHROPIC_API_KEY`; when set, the evidence packet (never stake or bankroll) is sent to api.anthropic.com and the UI says so.
- [ ] Alert channels (Discord webhook, ntfy, Pushover, Telegram) are the tester's own accounts; alert text contains the selection and price only.

## Known limitations to state in the invitation

* Demo mode is synthetic and labelled Demo everywhere; it has no predictive value.
* No live calibration, CLV or return figures exist yet.
* Player props are fetched per game on demand and cost credits.
* Crest images come from ESPN's CDN and fall back to initials offline.
