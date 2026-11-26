# Migration notes: older databases

Iridium 0.10 and 0.11 use database schema **version 5** (v4 added `paper_orders.tie_rule` and the paper-order ledger; v5 added the `watches` table). A database made by an earlier version is upgraded in place the first time 0.10 or later opens it (or by `python -m iridium migrate`). The upgrade only **adds** columns and tables and tags rows; it never deletes, rewrites or reinterprets historical values under new rules.

## The automatic backup

Before any schema statement runs on an older file, Iridium copies it with SQLite's online backup to `data/backups/pre-migrate-v{old version}-{timestamp}.sqlite`. The copy is taken from the **unmodified** file, the migration then runs inside one transaction (`BEGIN IMMEDIATE … COMMIT`), and a failure anywhere rolls the whole upgrade back, so the file is either fully upgraded or exactly as it was. `/api/backup` and the Settings → Back Up Now button write `data/backups/manual-v{version}-{timestamp}.sqlite` at any time. Tests: `test_upgrade_makes_backup_before_migration`, `test_interrupted_migration_is_all_or_nothing`, `test_cli_backup`.

## Before you upgrade

```
python -m iridium backup                 # copies data/iridium.sqlite to data/backups/iridium-<timestamp>.sqlite
```

`backup` uses SQLite's online backup, so it is safe while Iridium is running. Keep the copy until you are happy with the upgrade.

## What the upgrade does

| Table | Added | Legacy rows become |
|---|---|---|
| `events` | `environment`, `provider_ids`, `game_number` | `environment = 'demo'` when the ID starts with `demo-`, otherwise **`legacy_unverified`**: the old file did not say whether a row was live or demo, and Iridium does not guess |
| `quotes` | `source_ts`, `captured_ts`, `ingested_ts`, `status` | the old single timestamp is kept as the **captured** and ingested time; the source time stays **unknown** (it was never stored, so it is not invented) |
| `results` | `source` | unchanged |
| `signal_ledger` | `environment`, `selection_key`, `close_status`, `close_reason`, `close_ts`, `rules_version`, `score_version` | `environment` as for events; a row that already had a closing price gets `close_status = 'legacy_unverified'` because the close window cannot be checked after the fact |
| `journal` | `environment`, `selection_key`, `placed_at`, `unit_size_at_placement`, `price_source`, `prop_player`, `prop_stat`, `decision_id`, `settled_by`, `currency` | `environment = 'legacy_unverified'`; `unit_size_at_placement` is reconstructed as `stake / units` from the row itself when both were recorded, otherwise left empty (such a row shows dollar profit but no unit profit, rather than a unit figure priced by today's unit size) |
| new tables | `decisions`, `scans`, `settlements`, `journal_corrections`, `stats_cache` (with observation and expiry columns) | start empty |

The schema version is written to SQLite's `user_version` and the time of the migration to `meta.schema_migrated_at`. Running `migrate` again does nothing.

## What `legacy_unverified` means on screen

* Those rows are **kept** and visible in research, but they are **excluded** from every performance cohort: the ledger's beat-the-close rates, the hit-rate tracker, reliability multipliers and the recommendations record all filter by environment (`live`, `demo`, `replay`, `paper`), and `legacy_unverified` is none of those.
* A legacy signal with `close_status = legacy_unverified` is never counted as a qualified close.
* Nothing is backfilled. If you want a clean live record, start it by scanning; the old rows stay as history.

## Restoring

Stop Iridium, copy the backup file over `data/iridium.sqlite`, start again. A backup from an **older schema** is upgraded again on open (and backed up again first). `python -m iridium doctor` prints the schema version and row counts so you can confirm what you restored.

## Environment and data folder

The database lives in the `data` folder next to the app unless `IRIDIUM_DATA_DIR` says otherwise (or the app folder is read-only, in which case `~/Iridium/data` is used). `IRIDIUM_DB` overrides the file itself, which is how the test suite and the demo server keep their own databases apart from yours.
