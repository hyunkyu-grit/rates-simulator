# SESSION5_REPORT — Owner Decisions: Panel Surface · DB-Trades Disable · Accent Token

**Executed 2026-07-15, unattended**, on the merged state (precondition: SESSION4_REPORT GO — verified). Three commits on `feat/simulation-migration`, one per decision; **zero backend changes** (BE tree diff-free, suite re-run green). Screenshots and evidence JSON in this session's scratchpad: `C:\Users\infomax\AppData\Local\Temp\claude\C--Users-infomax\4540cbad-1581-47a1-853c-682169ab0734\scratchpad\` (`s5_home.png`, `s5_simulation.png`, `s5_portfolio.png`, `s5_rates-history.png`, `s5_entry-signals.png`, `s5_evidence.json`, `s5_contrast.json`).

| Decision | Commit |
|---|---|
| 1 — canonical panel surface = `--bg-surface` token | `4c2a4ac` |
| 2 — DB-trades source disabled behind flag | `46d2d83` |
| 3 — accent = DESIGN.md Marquee Blue `#3B82F6` | `777fd00` |

## Gates (all green, merged + this session's commits)

```
FE  tsc --noEmit          clean
FE  vitest                10 files / 81 tests passed (contract test untouched)
FE  next build (777fd00, detached worktree)   ✓ Compiled successfully in 5.3s · 13/13 pages
FE  eslint src            51 problems (24 errors / 27 warnings) — unchanged from Session 4
BE  pytest tests          233 passed, 4 xfailed  (and zero tracked diffs in IRS Pricer_Mock)
```

---

## Decision 1 — Canonical panel surface

- `src/app/globals.css` dockview block now defines **`--dv-group-view-background-color: var(--bg-surface)`** — the single source of truth. Dockview's built-in `#1e1e1e` can no longer leak through.
- All **seven** per-panel `bg-bg-secondary` paints removed from the four Simulation panel bodies (scenario-config ×1, curve-view ×1, distribution ×2 branches, results ×3 branches). Grep sweep found no other panel body in the app painting its own surface (the one `bg-bg-primary` hit is the `/dev` component gallery, not a dockview panel; `impact-grid`/`trade-entry` hits are row-hover/chip fills in orphaned legacy files).
- **Headless sample**: `.dv-groupview` computes `rgb(32, 43, 51)` = `#202B33` on **both** `/home` and `/simulation`; panel content containers are `transparent`. Screenshots show the two tabs on the identical surface.

**Contrast on the (slightly lighter) new Home surface** — every ratio drops a little by construction; per instruction, drops are reported, none was "fixed":

| Foreground | vs old `#1E1E1E` | vs new `#202B33` | Status |
|---|---|---|---|
| `--fg-primary` #F5F8FA | 15.63 | 13.53 | AA/AAA ok |
| `--fg-secondary` #C8D1D9 | 10.78 | 9.33 | AA/AAA ok |
| `--fg-muted` #8A9BA8 | 5.82 | 5.04 | AA ok |
| `--fg-dim` #5C7080 | 3.24 | **2.81** | was already <4.5; now also <3.0 → **finding F-1** |
| `--border-subtle` composited (non-text) | 1.03 | 1.08 | hairline-by-design (unchanged practice) |

Note: 2.81 is the ratio Simulation's panels have had all along (they were `#202B33` before this change) — Home simply joins them; nothing on Home visually broke (screenshot check: chart legends, caveat line, gridlines all legible).

## Decision 2 — DB-trades source disabled

- One flag at the single wiring point (`src/hooks/use-api.ts`): `TRADES_SOURCE_ENABLED = process.env.NEXT_PUBLIC_TRADES_SOURCE_ENABLED === "true"` → `enabled:` on the `useTrades()` query. Code path intact, nothing deleted; `tradesApi`, booking/cancel mutations, backend route, and alembic migrations untouched.
- A disabled query is behaviorally the 500 path minus the noise: `data` stays `undefined`, both consumers (`use-portfolio-positions`, `use-portfolio-risk`) already coalesce `?? []`, and TanStack v5 reports `isLoading:false / isError:false` for disabled queries — no spinner, no error state.
- **No dangling UI**: DB-trade rows only ever merged into the Positions grid (no trades-labelled section exists); `usePortfolioRiskBuckets`'s sole component consumer is the orphaned `impact-grid.tsx` (not mounted).
- **Headless check**: `/portfolio` now issues **zero** `/api/trades` requests, **zero console errors, zero failed requests** (previously 500 ×2 per load), grid rows intact (`s5_portfolio.png`).

**Re-enable steps (the owner's path when the DB decision lands):**
1. Apply the migrations: `cd "IRS Pricer_Mock" && alembic upgrade head` (creates `infomax.trade_specification` et al.).
2. Add `NEXT_PUBLIC_TRADES_SOURCE_ENABLED=true` to `UIUX_test/.env.local`.
3. Restart the frontend (`start-frontend.ps1`). No code change needed.

## Decision 3 — Accent = Marquee Blue `#3B82F6`

**Token table (all in `src/app/tokens.css`; every derivative keeps its original relationship — identical RGB at its original alpha):**

| Token | Before | After | Derivation |
|---|---|---|---|
| `--accent` | `#137CBD` | `#3B82F6` | base (DESIGN.md:162 source of truth) |
| `--accent-dim` | `rgba(19,124,189,0.60)` | `rgba(59,130,246,0.60)` | α .60 unchanged |
| `--accent-soft` | `rgba(19,124,189,0.15)` | `rgba(59,130,246,0.15)` | α .15 unchanged |
| `--accent-ghost` | `rgba(19,124,189,0.07)` | `rgba(59,130,246,0.07)` | α .07 unchanged |
| `--heat-5…1` | `rgba(19,124,189, .90/.65/.42/.22/.08)` | `rgba(59,130,246, same)` | density scale = accent alphas |
| `--sem-info`, `--sem-info-soft`, `--sem-risk`, `--sem-risk-soft` | `var(--accent)` aliases | *(text unchanged)* | follow automatically |
| header comment | "Pantone 158C (#F58220)" (stale, wrong even before) | "Marquee Blue #3B82F6" | doc/code agreement |

**Sync-by-convention literals** (canvas/lightweight-charts can't resolve CSS vars) — all updated, alphas unchanged: `spread-pnl-chart.tsx` `PNL_LINE`, `pnl-trace-panel.tsx` series color, `entry-signals/chart-theme.ts` `CHART_COLORS.accent`, `heatmap-pill.tsx` rgba, `portfolio-heatmap.tsx` rgba, `simulation/lib/chart-theme.ts` `resolveCssVar("--accent", …)` fallback. Grep confirms **no live `#137CBD`/`rgba(19,124,189,…)` remains in `src`** (two historical "was …" comments left as history). `--chart-*` palette (`#2B95D6` etc.) is a separate chart palette, not accent-derived — untouched by design. DESIGN.md already says `#3B82F6` throughout (frontmatter + §Primary), so doc↔code agree in both directions with no doc edit needed.

**Verification**: headless `--accent` resolves `#3b82f6`; Simulation Run button paints `rgb(59,130,246)`; screenshots across the five tabs (accent appears on: Run button, sliders, active-nav bar, tab underlines, 180-Days figure, curve/P&L chart lines, toggles, links). Zero console/network errors on all five tabs. In-context judgment: the brighter blue reads coherently everywhere; no surface looked wrong.

**Contrast table (WCAG, computed):**

| Usage | Old `#137CBD` | New `#3B82F6` | Threshold | Status |
|---|---|---|---|---|
| White label on accent fill (primary buttons, ~13–14px) | 4.52 | **3.68** | 4.5 (AA normal) | **fails → finding F-2** (passes 3.0 large/bold) |
| Accent on `--bg-surface` #202B33 (links, focus rings) | 3.19 | 3.92 | 3.0 UI / 4.5 text | improved; UI ok, small-text still <4.5 (pre-existing) |
| Accent on `--bg-base` #293742 | 2.70 | 3.32 | 3.0 UI | improved, now passes UI |
| Accent on `--bg-raised` #30404D | 2.36 | **2.90** | 3.0 UI | improved but still just under → noted in F-2 |
| White on hover (`--accent-dim` .60 over surface) | 7.21 | 6.31 | 4.5 | ok |
| `--fg-primary` on selected row (`--accent-soft` .15 over surface) | 11.61 | 11.21 | 4.5 | ok |

## Findings for owner eyes (reported, deliberately not fixed — out of scope)

| # | Finding |
|---|---|
| **F-1** | `--fg-dim` (#5C7080) on the canonical surface is **2.81:1** — below even the 3.0 large-text line. It was already sub-AA (3.24) on Home's old surface and has been 2.81 on Simulation all along, so this is now a *uniform* pre-existing condition, not a regression — but if `fg-dim` carries any information a trader must read (e.g. micro timestamps), consider lightening the token one step. |
| **F-2** | White-on-accent drops to **3.68:1** with Marquee Blue — below AA 4.5 for the normal-size labels used on primary buttons (시뮬레이션 실행, Add Position, Log In). Per instruction no alternative blue was picked. Owner options, for reference only: bold/≥18.7px labels pass at 3.0; or DESIGN.md's own light-mode Marquee `#2563EB` reads **5.17:1** with white if a text-bearing-fill variant is ever wanted. Related: accent-as-UI on `--bg-raised` is 2.90 (improved from 2.36, still marginally under 3.0). |
| Note | The entry-signals inner chart panes render darker than the panel surface (their own chart background token) — pre-existing design, unaffected by Decision 1, mentioned only so the screenshot isn't misread as a surface inconsistency. |

Services were left running (`:8000` no-reload backend, `:3000` dev) — both hot-reloaded/serving the committed state.
