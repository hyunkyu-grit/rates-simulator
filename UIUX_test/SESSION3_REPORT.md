# SESSION3_REPORT — Simulation: `/api/simulate` ported into irs_pricer + style alignment

**Session facts.** Executed 2026-07-15, unattended, entirely in fresh git worktrees to avoid index contention with the parallel upload-path session:

| Repo | Worktree | Branch | Forked from |
|---|---|---|---|
| IRS Pricer_Mock | `Rates Portfolio/wt-s3-be` | `s3/simulate-port` | `v2` @ `73244dc` |
| UIUX_test | `Rates Portfolio/wt-s3-fe` | `s3/simulation-style` | `feat/simulation-migration` @ `d91bf4f` |

Both fork points already include the parallel session's upload commits that landed mid-session. **Nothing was committed to `v2` or `feat/simulation-migration` directly** (they are checked out in the main working copies, which the parallel session owns) — merging `s3/simulate-port` → `v2` and `s3/simulation-style` → `feat/simulation-migration` is the one manual step left for the owner. Test servers used ports 8100 (ported backend), 8200 (source backend, for golden capture), 3100 (Next dev) and were all shut down at session end; the live `:3000`/`:8000` instances were never touched.

---

## Task 1 — `/api/simulate` ported (single backend) — DONE

**Commits (BE):** `773e33b` feat(simulate): port rates-simulator's /api/simulate as a first-class route · `2377e62` fix(simulate): tolerate the live bridge's empty irsCurves

### Architecture

- `irs_pricer/services/simulation_service.py` — the source's module-level helpers + the body of its `simulate()` endpoint (`rates-simulator-main/backend/main.py`), transcribed essentially verbatim (comments included) onto this repo's `engine/quant_engine.py`, which is **byte-identical** to the source's (`diff` verified) — so all numbers come from the same engine code. The whole ported module is glue over `qe.*`; splitting fragments into `engine/` would have added divergence risk for zero purity gain, so the service layer owns it and the router stays thin.
- `irs_pricer/api/routers/simulate.py` — thin router, `prefix="/api"`, registered in `api/app.py` (38th route). **Typed `response_model=SimulateResponse`** (deliberately not repeating the analytics routers' gap; `tests/test_simulate_api.py::test_route_is_sync_and_typed` pins both this and that the handler is `def`, not `async def` — same event-loop rationale as `portfolio_analytics.py`).
- The wire DTOs keep the **frozen frontend contract** (`simulate-dto.ts`): camelCase, `FrontendPosition` shape, open `chartData` rows (`extra="allow"`). No frontend API-layer change was needed or made; `simulation-api.contract.test.ts` is untouched and green.

### Numerical evidence

1. **Full-response golden parity vs the real source implementation.** The source backend was run from its own venv on :8200 and POSTed a representative request built exactly as the frontend's `buildSimulateRequest()` builds one (`generateShockCurves` transcribed node-for-node): 3 bonds across short/blend/long zones (incl. one maturing inside the horizon), receive-fixed 2Y + pay-fixed 5Y IRS with real schedule dates, one BOK cut (−25bp), ramp+matrix, 30-day waypoints, 90-day horizon, v5 tenor-label `irsCurves`. Comparing the ported route's response to the captured golden:

   ```
   total diffs: 0            (recursive compare, rel_tol=1e-9, abs_tol=1e-6)
   chartData: EXACT MATCH    (61 rows, every rounded int equal)
   summary: EXACT MATCH      {'finalMTM': -254095011, 'finalCarry': 36920495,
                              'finalSwap': 26167885, 'finalTotal': -191006631, 'breakEvenDay': -1}
   bookDailyPnLs: EXACT MATCH
   irsSettlementEvents: EXACT MATCH
   irsDailyReconciliation: EXACT MATCH
   ```

   Request + golden are frozen as `tests/data/simulate_request_representative.json` / `simulate_golden_source_response.json` and re-asserted on every pytest run (`test_matches_source_backend_golden`), with the headline summary numbers additionally pinned as literals in the test. Environments: source numpy 2.4.6/scipy 1.17.1, port numpy 2.5.1/scipy 1.18.0, holidays 0.100 both — exact agreement across that version gap.

2. **Hand-derived analytic case** (`test_bond_only_analytic`, independent of any golden): single 1Y bond, +10bp parallel step, 10 days from Mon 2026-01-05 → day-1 MTM `= 1e6·364/365·(−10) = −9,972,603`, day-1 carry `= 1e10·0.001/365 = 27,397`, final carry `= 10 cal-days · that = 273,973`, plus book-P&L carry/funding cancellation and pvbpSensitivity aggregation — all asserted exactly.

### Behavioral differences vs the source (complete list)

| # | Difference | Materiality |
|---|---|---|
| 1 | **Empty `irsCurves` no longer kills the request.** The source 500s (its daily-KRD recon loop bootstraps the par curve unconditionally; `build_bumped_curves` raises `ValueError: min() iterable argument is empty` — reproduced against the running source 2026-07-15). The port skips the recon loop when the par curve is empty: `irsDailyReconciliation: []`, all bond-side outputs normal. **This was load-bearing, not cosmetic:** the live S6 bridge (`position-bridge.ts`) sends `irsParRates: []` on every real run (its comment "the backend tolerates this" was wrong), so without the guard every real click on 시뮬레이션 실행 would still have failed after the port landed. IRS positions with an empty curve still fail like the source. Covered by `test_bond_only_empty_irs_curves`. | Deliberate, required by the live caller |
| 2 | `build_pvbp_sensitivity` is pandas-free (pandas is not an irs_pricer dependency): plain-dict group-by-sum over the same rows. Golden comparison showed zero float diffs vs the source's DataFrame path on the representative request. | None observed |
| 3 | `print()` diagnostics → module logger with the same text; `build_chart_data`'s annotation corrected to the 4-tuple it actually returns. | None (non-wire) |
| 4 | Error envelope: engine crashes surface through irs_pricer's app middleware as JSON `{"detail": "서버 오류: …"}` 500s (with CORS headers) instead of the source's bare `Internal Server Error`; and under the production app, an empty-curve bootstrap with IRS positions maps to a 400 `CurveBootstrapError` (curve_cache is installed at lifespan). The frontend's `simulationApi` reads `detail` either way. | Improvement; same failure classes |
| 5 | Response includes `status: "ok"` (source extra, kept) — the frontend DTO ignores it. | None |

### Gates (backend)

```
$ python -m pytest tests          (wt-s3-be, final state)
226 passed, 4 xfailed, 1 warning in 3.44s
```

(4 xfailed are pre-existing engine-regression xfails, untouched. Bare `pytest` from the repo root trips over dev scripts in `scripts/test_*.py` — pre-existing, the suite convention is `pytest tests`.)

Live server check: `uvicorn irs_pricer.api.app:app --port 8100` from the worktree, then `POST /api/simulate` with the representative request → **HTTP 200 in 0.49s** with the exact golden summary; bridge-shaped request (empty `irsCurves`) → **HTTP 200**, `irsDailyReconciliation: []`.

---

## Task 2 — Style alignment (panel surface EXCLUDED) — DONE

**Commit (FE):** `56706c2` style(simulation): put Scenario Config controls on the design system

1. **Run button** → sanctioned `<Button variant="primary" size="lg">` (36px, system `hover:bg-[var(--accent-dim)]`, `disabled:opacity-40`), replacing the raw ~46px `<button>` with `hover:opacity-90` and bespoke disabled colors. `w-full` retained via className; label/disabled behavior unchanged (panel interaction tests pass unmodified).
2. **Inputs** → the `<Input>` recipe (filled `bg-tertiary`, transparent border at rest, 4px radius, `h-8`, body typography, `focus:border-sem-info`) for all six off-recipe fields: 목표 변동, tenor spreads ×3, credit spreads ×4 (one map site), IRS 스프레드, BOK-event date and bp. Each sits in a `min-w-0 flex-1` (or fixed-width) wrapper because the primitive carries its own label/error wrapper div. One deliberate micro-deviation: the event-bp cell keeps `px-2` in a `w-16` slot (the recipe's `px-3` doesn't fit 56px); height/fill/radius/typography are on-recipe.
3. **Sliders — decision: built the primitive** (`src/components/ui/slider.tsx`). A minimal `<Slider>`: native `<input type="range">` restyled via vendor pseudo-element utilities — hairline `bg-bg-tertiary` track, 12px thumb at the sanctioned 4px radius (**no `rounded-full`**), color-only hover to `--accent-dim`, 1px accent focus ring, `disabled:opacity-40`. Native semantics (`role="slider"`, keyboard arrows) preserved — `getAllByRole("slider")` tests pass unchanged. Chose the primitive over per-slice CSS because the control now exists for the next consumer and the slice stays free of styling exceptions; no follow-up ticket needed.
4. **Not touched:** panel backgrounds on both tabs (`bg-bg-secondary` panels + `globals.css` dockview block exactly as before — owner decision pending), and no raw hex anywhere — the slice token lint (rule C) is green.

**Necessary side-fix (same commit):** the slice boundary lint (rule B in `eslint.config.mjs`) had a latent bug — under gitignore semantics a path can't be re-included while its parent directory is excluded, so `!@/components/ui/**` never worked (`@/components` was excluded by `@/*` and never re-included; `@/lib/**` worked only because its parent is `@`). The slice literally could not import the design system it's instructed to use, and `pricer-page.tsx`/`trade-entry.tsx` carried 3 false-positive errors. Adding `!@/components` realises the rule's documented intent; a probe import of `@/components/does-not-exist` from the slice still errors (negative control verified).

---

## Task 3 — Orphaned recharts staging files deleted — DONE

**Commit (FE):** `06b7b27` chore(simulation): delete the two orphaned recharts staging files

Import-graph check: the only mentions of `scenario-simulator.tsx` / `scenario-preview-chart.tsx` in `src` were their mutual import, comments, and README/docs — zero live importers. Deleted both; updated the `index.ts` banner, the README slice table, and removed their stale entries from the hex-ban lint ignores.

**eslint `src` counts (pnpm tree, measured via stash swap on identical deps):**

| State | Problems | Errors | Warnings |
|---|---|---|---|
| Session start | 78 | 50 | 28 |
| After Task 3 (orphans deleted) | 54 | 27 | 27 |
| After Task 2 (incl. boundary-rule fix clearing 3 pre-existing false positives) | **51** | **24** | **27** |

The orphans' share was 23 errors + 1 warning. The remaining 51 problems predate this session (legacy `pricer-page/trade-entry/impact-grid` staging files, `api-client`/`api-types` `any`s, etc.) and were out of scope.

---

## Frontend gates (final committed state, `wt-s3-fe`)

```
$ npx tsc --noEmit                 → clean (exit 0)
$ npx vitest run                   → Test Files 10 passed (10) · Tests 81 passed (81)
                                     (simulation-api.contract.test.ts UNCHANGED and green)
$ npx eslint src                   → 51 problems (24 errors, 27 warnings)  [was 78/50/28]
$ npx next build                   → ✓ Compiled successfully in 4.4s · 13/13 static pages
```

Worktree install note: the repo is a **pnpm** project (`pnpm-lock.yaml`; peers like `@testing-library/dom` come via pnpm's auto-peer install). A plain `npm install` produces a tree where `tsc` fails on `@testing-library/react` re-exports — use `pnpm install --frozen-lockfile`.

## End-to-end evidence

**(a) Direct, committed-config path (my backend on :8100):** representative request → `HTTP 200 in 0.49s`, summary exactly `{"finalMTM": -254095011, "finalCarry": 36920495, "finalSwap": 26167885, "finalTotal": -191006631, "breakEvenDay": -1}`, 61 chartData rows, all seven contract keys.

**(b) Through the Next rewrite — with the target swapped to my port.** The committed rewrite hardcodes `127.0.0.1:8000`, which is the live backend that won't serve the route until this branch merges and it restarts. To exercise the rewrite mechanics I pointed the worktree's `next.config.ts` at `127.0.0.1:8100` (**local, uncommitted, reverted after** — the committed file is untouched), ran `next dev -p 3100`:

```
POST http://127.0.0.1:3100/api/simulate  (representative)  → HTTP 200 in 0.48s, golden summary
POST http://127.0.0.1:3100/api/simulate  (bridge shape)    → HTTP 200
```

**I could not and did not test the production `:8000` rewrite path** — that check happens after merge, when the main backend restarts with the simulate router. Given (a) + (b) it should pass by construction, but it is the one unverified link.

**(c) Browser click-path (headless Chromium/Playwright), same temp stack:** seeded `bond-positions` (2 bonds), `auth-storage`, `upload-storage`; loaded `/simulation`; clicked **시뮬레이션 실행**:

```
simulate responses: [(200, 'http://localhost:3100/api/simulate')]
results panel labels rendered: True     (Total Return 요약: 채권 MTM −21,437만 · Total Return −68,310만)
error banner shown: False
canvas elements (charts painted): 14    (Curve View + Distribution/Total-Return 누적 궤적 both drawing)
CLICK-PATH E2E PASS
```

Screenshot: scratchpad `simulation_after_run_s3.png` (also shows the Task 2 restyle live: system button, filled 32px inputs, flat sliders).

## Forbidden-file confirmation

Full diff of both session branches against their fork points touches **only**:

- BE: `irs_pricer/api/app.py`, `irs_pricer/api/routers/simulate.py`, `irs_pricer/services/simulation_service.py`, `tests/test_simulate_api.py`, `tests/data/*` — **not** `irs_pricer/loaders/portfolio.py`, **not** `services/upload_service.py`.
- FE: `eslint.config.mjs`, `src/components/ui/slider.tsx`, `src/features/simulation/{README.md,index.ts,components/panels/scenario-config-panel.tsx}`, the two deletions — **not** `src/app/upload/page.tsx`, **not** `src/app/globals.css`, **not** any portfolio grid/details file. Panel backgrounds on Home and Simulation are bit-for-bit unchanged.

## Open questions / follow-ups

1. **Merge + restart** (owner): merge `s3/simulate-port` → `v2`, restart the `:8000` uvicorn, merge `s3/simulation-style` → `feat/simulation-migration`; then the one unverified link (production rewrite path) can be confirmed with a single click on 시뮬레이션 실행.
2. **S6 bridge data gaps now visible in real output** (pre-existing, documented in `position-bridge.ts`, not introduced here): `krdMap: {}` → `pvbpSensitivity` all zeros; `irsParRates: []` → no IRS par curve (recon table empty by design); `dailyShockCurves` empty → `bookDailyPnLs` reduces to carry−funding; `fundingRate` fixed at 4.2% makes carry deeply negative vs ~2.9% book yields. Wiring the real par curve/daily-move sources into the bridge is the natural next session.
3. **Ported as-is from the source, flagged but not changed:** `summary` is assembled from the *rounded* final chart row; the IRS branch of `calculate_daily_mtm` re-checks `_is_matured` redundantly; `breakEvenDay` requires `totalPnL ≥ 0` while MTM < 0 (its narrow BEP definition). All faithful to source per the contract-fidelity instruction.
4. **Slider primitive** exists now (`src/components/ui/slider.tsx`) — no follow-up needed; consider adopting it wherever the next range input appears.
5. Session artifacts: worktrees `wt-s3-be`/`wt-s3-fe` left in place (delete with `git worktree remove` after merging); golden-capture scripts and screenshots live in the session scratchpad only.
