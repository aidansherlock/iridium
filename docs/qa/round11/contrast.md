# Round 11 contrast check (WCAG 2.2, computed 2026-11-04)

The supporting-text colour `--text-context` (`#A8C7E8`) replaces the old muted grey on retained captions, table subs, legends and notes. Every surface it sits on, including the selected row and 16% tinted chips, is checked below. Text needs 4.5:1.

| Pair | Ratio | Needs | Result |
|---|---|---|---|
| context text on canvas | 11.11:1 | 4.5:1 | pass |
| context text on panel | 10.36:1 | 4.5:1 | pass |
| context text on elevated | 9.32:1 | 4.5:1 | pass |
| context text on selected | 8.12:1 | 4.5:1 | pass |
| context text on bg4 | 7.05:1 | 4.5:1 | pass |
| context text on good chip (16% over panel) | 7.41:1 | 4.5:1 | pass |
| context text on good chip (16% over elevated) | 6.49:1 | 4.5:1 | pass |
| context text on bad chip (16% over panel) | 8.01:1 | 4.5:1 | pass |
| context text on bad chip (16% over elevated) | 7.15:1 | 4.5:1 | pass |
| context text on warn chip (16% over panel) | 7.11:1 | 4.5:1 | pass |
| context text on warn chip (16% over elevated) | 6.3:1 | 4.5:1 | pass |
| context text on cyan chip (16% over panel) | 7.3:1 | 4.5:1 | pass |
| context text on cyan chip (16% over elevated) | 6.46:1 | 4.5:1 | pass |
| context text on violet chip (16% over panel) | 7.85:1 | 4.5:1 | pass |
| context text on violet chip (16% over elevated) | 6.89:1 | 4.5:1 | pass |
| context text on panel gradient top #131A26 | 9.97:1 | 4.5:1 | pass |
| t1 value text on canvas | 18.41:1 | 4.5:1 | pass |
| t3 label text on panel | 7.33:1 | 4.5:1 | pass |

**0 failures.**

Context vs cyan link colour (`#38DDF8`): luminance ratio 1.07:1. The two are told apart by saturation and by role (links and actions are always cyan and interactive; supporting text never is), not by brightness, so the separation also holds for colour-blind viewers through position and weight.

Round 10 tables for the base palette remain valid: `docs/qa/round10/contrast.md`.
