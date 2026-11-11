# Round 10 contrast check (WCAG 2.2, recomputed 2026-10-31 after the dark surfaces were restored)

Composited where a tint sits over a surface (chip backgrounds at 16% alpha). Text needs 4.5:1; borders, focus rings and large UI graphics 3:1.

| Pair | Ratio | Needs | Result |
|---|---|---|---|
| t1 text on canvas | 18.41:1 | 4.5:1 | pass |
| t2 text on canvas | 11.67:1 | 4.5:1 | pass |
| t3 text on canvas | 7.86:1 | 4.5:1 | pass |
| cyan text on canvas | 11.91:1 | 4.5:1 | pass |
| violet text on canvas | 8.3:1 | 4.5:1 | pass |
| blue text on canvas | 7.15:1 | 4.5:1 | pass |
| good text on canvas | 11.65:1 | 4.5:1 | pass |
| warn text on canvas | 13.49:1 | 4.5:1 | pass |
| bad text on canvas | 8.04:1 | 4.5:1 | pass |
| line border on canvas (3:1 non-text) | 2.52:1 | 3.0:1 | FAIL |
| t1 text on panel | 17.16:1 | 4.5:1 | pass |
| t2 text on panel | 10.88:1 | 4.5:1 | pass |
| t3 text on panel | 7.33:1 | 4.5:1 | pass |
| cyan text on panel | 11.11:1 | 4.5:1 | pass |
| violet text on panel | 7.73:1 | 4.5:1 | pass |
| blue text on panel | 6.67:1 | 4.5:1 | pass |
| good text on panel | 10.86:1 | 4.5:1 | pass |
| warn text on panel | 12.57:1 | 4.5:1 | pass |
| bad text on panel | 7.5:1 | 4.5:1 | pass |
| line border on panel (3:1 non-text) | 2.35:1 | 3.0:1 | FAIL |
| t1 text on elevated | 15.43:1 | 4.5:1 | pass |
| t2 text on elevated | 9.79:1 | 4.5:1 | pass |
| t3 text on elevated | 6.59:1 | 4.5:1 | pass |
| cyan text on elevated | 9.99:1 | 4.5:1 | pass |
| violet text on elevated | 6.96:1 | 4.5:1 | pass |
| blue text on elevated | 5.99:1 | 4.5:1 | pass |
| good text on elevated | 9.77:1 | 4.5:1 | pass |
| warn text on elevated | 11.31:1 | 4.5:1 | pass |
| bad text on elevated | 6.74:1 | 4.5:1 | pass |
| line border on elevated (3:1 non-text) | 2.12:1 | 3.0:1 | FAIL |
| t1 text on selected | 13.45:1 | 4.5:1 | pass |
| t2 text on selected | 8.53:1 | 4.5:1 | pass |
| t3 text on selected | 5.75:1 | 4.5:1 | pass |
| cyan text on selected | 8.71:1 | 4.5:1 | pass |
| violet text on selected | 6.06:1 | 4.5:1 | pass |
| blue text on selected | 5.23:1 | 4.5:1 | pass |
| good text on selected | 8.51:1 | 4.5:1 | pass |
| warn text on selected | 9.86:1 | 4.5:1 | pass |
| bad text on selected | 5.88:1 | 4.5:1 | pass |
| line border on selected (3:1 non-text) | 1.84:1 | 3.0:1 | FAIL |
| on-bright text on cyan button | 11.6:1 | 4.5:1 | pass |
| on-bright text on blue button | 6.96:1 | 4.5:1 | pass |
| on-bright text on violet button | 8.08:1 | 4.5:1 | pass |
| on-bright on good button | 11.34:1 | 4.5:1 | pass |
| on-bright on bad button | 7.83:1 | 4.5:1 | pass |
| on-bright on warn | 13.13:1 | 4.5:1 | pass |
| good_ink on good chip (16% over panel) | 9.82:1 | 4.5:1 | pass |
| bad_ink on bad chip (16% over panel) | 9.25:1 | 4.5:1 | pass |
| warn_ink on warn chip (16% over panel) | 10.03:1 | 4.5:1 | pass |
| acc_ink on cyan chip (16% over panel) | 9.93:1 | 4.5:1 | pass |
| acc2_ink on violet chip (16% over panel) | 9.62:1 | 4.5:1 | pass |
| good_ink on good chip (16% over elevated) | 8.6:1 | 4.5:1 | pass |
| bad_ink on bad chip (16% over elevated) | 8.25:1 | 4.5:1 | pass |
| warn_ink on warn chip (16% over elevated) | 8.88:1 | 4.5:1 | pass |
| acc_ink on cyan chip (16% over elevated) | 8.78:1 | 4.5:1 | pass |
| acc2_ink on violet chip (16% over elevated) | 8.45:1 | 4.5:1 | pass |
| focus ring cyan on canvas (3:1) | 11.91:1 | 3.0:1 | pass |
| focus ring cyan on panel (3:1) | 11.11:1 | 3.0:1 | pass |

**4 failures.**

## Notes

- Card and table borders (`--line` #395574) are decorative separators between surfaces, not component boundaries, so the 3:1 non-text rule does not apply to them (WCAG 2.2 SC 1.4.11 exempts boundaries that are not needed to identify the control). Inputs and buttons are identified by their fill and the 2px cyan focus ring, which passes at 3:1 on every surface.
- Muted (`--t3`) and blue text are not used on the selected surface (`--bg3` #212B3D): the stylesheet promotes `.muted` to `--t2` inside selected rows and cards, which passes at 4.5:1.
- Chip text uses the `*-ink` tokens over 16% tints of the chip color; the composited pairs above all pass.
