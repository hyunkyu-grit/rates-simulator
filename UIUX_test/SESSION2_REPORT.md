# SESSION2_REPORT — Home Hardening + Period PnL Comparison + PVBP Full Columns

**Executed 2026-07-15, unattended.** Built on the merged mainlines (`feat/simulation-migration` @ `290bdd4`, `v2` @ `da60888`) in fresh worktrees to avoid index contention with the concurrent Session 5. All three tasks landed with green gates; verified live end-to-end against a byte-faithful upload seed on this session's own service instances (FE :3002 → BE :8002 on a scratch copy of `Data/`; the owner's :3000/:8000 services were not touched).

## 1. Summary

| Task | Status | Commits |
|---|---|---|
| 1. S3 empty-state hardening | **Done, verified live both ways** | FE `d01ca9a` |
| 2. Period PnL (WTD/MTD/YTD) | **Done, reconciliation identity holds on the real book** | BE `5684094`, FE `be9067e` |
| 3. PVBP matrix all 16 tenor columns | **Done, every row reconciles to zero residual** | FE `14cdfee` |

Branches (unmerged, ready for integration): `s2/home-analytics` in both repos — worktrees at `Rates Portfolio/wt-s2-fe` and `Rates Portfolio/wt-s2-be`. Merging is deliberately left to the integration pass because Session 5 may still be committing to the FE mainline.

## 2. Gates (all on the final branch state)

| Gate | Result |
|---|---|
| BE `pytest tests` | **245 passed, 4 xfailed** (baseline 233 + 12 new: 11 service + 1 full-stack endpoint contract) |
| FE `tsc --noEmit` | clean |
| FE `vitest run` | **95/95** (baseline 81 + 14 new) |
| FE `next build` | ✓ compiled successfully, 13/13 pages |
| FE `eslint src` | **51 problems (24 errors / 27 warnings)** — exactly the Session-3/4 baseline; no new lint debt |

## 3. Task 1 — S3 empty-state hardening

The silent state that hid the Home charts for weeks (bonds in the store, every `issueDate`/`maturityDate` empty → `useAllocationHistory` disables its query → `{allocation && …}` renders nothing) now has an explicit UI. Three states are distinct:

1. **No positions at all** — unchanged upload prompt.
2. **Positions exist, zero schedulable bonds** — NEW visible notice: headline `배분 차트를 표시할 수 없습니다`, cause naming the count and the missing fields (`채권 273종목 모두 발행일·만기일이 비어 있어 과거 시점 재평가가 불가능합니다`), remedy (`Upload 탭에서 Process Files를 다시 실행하면 날짜가 채워집니다`). An IRS-only book gets a remedy-free variant (`표시할 채권 포지션이 없습니다 — 배분 차트는 채권 전용입니다`) because re-processing wouldn't help there.
3. **Normal data** — charts, unchanged.

Mechanics: `use-allocation-history.ts` now exposes `bondCount`/`schedulableCount` (the schedulability filter and payload mapping were also extracted as shared exports — see Task 2). The notice uses the panel's existing centered-text vocabulary and tokens (`text-body-strong/text-fg-primary`, `text-body/text-fg-muted`, `text-micro/text-fg-dim`) — no card, no new pattern. The ribbon's tolerant data source is untouched and keeps rendering above the notice.

**Tests** (`portfolio-overview.test.tsx`, 12/12): the three-state branch logic, notice absent when schedulable bonds exist, notice absent on the bare no-positions prompt, IRS-only variant without the false remedy.

**Live verification**: post-fix seed → charts render, KPI ribbon byte-identical to baseline (평가금액 3.76조 · 액면금액 3.78조 · 평균 YTM 3.011% · 헷지 듀레이션 0.48Y), no notice (`s2_normal_home.png`); deliberately date-stripped seed (273 bonds, all dates blanked) → notice with cause and remedy renders where the charts would be, ribbon still up, zero console errors (`s2_stripped_home.png`).

## 4. Task 2 — Period PnL comparison (WTD / MTD / YTD)

### Backend (`POST /api/portfolio/period-pnl`, BE `5684094`)

- `build_period_pnl` in `portfolio_analytics_service.py`: per-book + Total 평가금액(NPV)-based PnL of the **current book revalued at each baseline** vs the current date.
- **One date-resolution path**: baselines come from `allocation_history_service.resolve_anchors` (`lastWeekEnd`/`lastMonthEnd`/`lastYearEnd`), the same KR-business-day snap the allocation charts use; a test pins baseline == anchor identity. Each figure carries its resolved `baseline_date`.
- **One revaluation path**: both legs price through `revalue_bond` (formerly `_revalue`, made public) — this is what makes the telescoping identity below exact.
- **Blank-not-zero**: `pnl=null` when the baseline predates all market data (then `baseline_date=null` too) or nothing is priceable at both dates. Unpriceable bonds (no credit curve) are excluded from the sum — never zero-filled — and flip `complete=false`; not-yet-issued/matured bonds are expected exclusions disclosed via `excluded_not_held`/`included_positions`. Aggregation over populated rows only is documented in `_period_figure`'s docstring.
- **Pydantic `response_model=PeriodPnlResponse`** declared (no F-09 repeat); endpoint is sync (`def`) and added to the event-loop guard test.
- Request reuses `AllocationHistoryRequest`; the router's `BondSnapshotInput` mapping is factored into `_to_bond_snapshot_inputs`, shared by both endpoints.

### Frontend (FE `be9067e`)

`usePeriodPnl` (no book filter — the response carries per-book rows plus Total) feeds a ribbon **inside the Daily P&L panel, above the table** — established ribbon style, no new card. Sign-based semantic colour; null renders an em-dash with an explanatory tooltip (never 0); partial figures carry the same ‡ the daily table's partial Totals use; every figure shows `vs <resolved baseline date>`. The ribbon is absent entirely when no bonds are schedulable (Portfolio Overview already names that state).

**Methodology honesty**: the exact caveat treatment the allocation charts use, directly under the figures: *기간 손익은 실현 손익이 아니라 **현재 보유 채권을 각 기준일 시장데이터로 재평가**한 값입니다. 기준일 당시 미발행 종목은 제외됩니다.*

### Worked WTD reconciliation (real book, real curves — `Data/` bytes)

Live figures (as_of 2026-07-15, Total row): **WTD +406.5M vs 2026-07-10 · MTD +3.04B vs 2026-06-30 · YTD −10.57B vs 2025-12-31** (WTD/MTD over 230 included bonds, 43 excluded as matured; YTD over 205, +25 more excluded as not yet issued; 0 unpriceable → all complete).

WTD identity, V(d) = Σ model NPV over the same 230 bonds:

```
V(2026-07-10) = 3,209,185,760,265.66
V(2026-07-13) = 3,209,512,750,009.14   dV(7/10→7/13) = +326,989,743.48
V(2026-07-14) = 3,209,316,606,627.35   dV(7/13→7/14) = −196,143,381.79
V(2026-07-15) = 3,209,592,301,345.97   dV(7/14→7/15) = +275,694,718.62
sum of daily revaluation changes       = +406,541,080.30
API WTD pnl                            = +406,541,080.30   (|diff| = 0.0004 KRW)
```

Reconciles exactly to displayed precision (display = 0.1M). This is why the current leg is the model's revaluation and not the workbook's 평가금액 column — mixing bases would break the identity (documented in `build_period_pnl`'s docstring).

### Holiday-resolution tests (`test_period_pnl.py`)

- **한글날 2026-10-09 falls on a Friday**: for Monday 2026-10-12 the WTD baseline resolves to **Thursday 2026-10-08** (no market data on the holiday).
- Weekend month-end: nominal 2026-05-31 (Sun) → **2026-05-29 (Fri)**.
- KRX Dec-31 no-session: YTD baseline → **2025-12-30**.
- Plus: baseline-predates-data blank, unpriceable-excluded-not-zero-filled, all-unpriceable → null, mid-period issue as expected exclusion, per-book+Total aggregation, book filter, and the full-stack endpoint contract (response round-trips through `PeriodPnlResponse`, null survives JSON).

## 5. Task 3 — PVBP Sector×Tenor matrix: all 16 columns

`TENOR_COLS` now mirrors the backend's `_TENOR_COLUMNS` verbatim (1D · 3M · 6M · 9M · 1Y · 1.5Y · 2Y · 3Y · 4Y · 5Y · 6Y · 7Y · 8Y · 9Y · 10Y · 30Y). The table takes a computed `minWidth` (1,204px) and scrolls horizontally inside the panel's existing `overflow-auto` wrapper — data is never dropped at any width. Credit-quality row order untouched (server-ordered, rendered as received: 국고채 → 통안채 → 공사채 → 특은채 → 시은채 → 여전채 → 회사채 → IRS → 합계, verified in test and screenshot). The old hidden-bucket footnote is repurposed as a dead-man switch: silent now, but if the backend ever grows a bucket the table doesn't know, it names the bucket and the amount instead of silently understating Total again.

**Reconciliation (live payload, `s2_normal_evidence.json`)** — every row's 16 cells sum to its Total:

| Row | Cell sum (₩/bp) | Total | Residual |
|---|---|---|---|
| 국고채 | +29,278,030.21 | +29,278,030.21 | 0 |
| 통안채 | +1,007,323.99 | +1,007,323.99 | 0 |
| 공사채 | +50,605,320.76 | +50,605,320.76 | 0 |
| 특은채 | +74,952,365.13 | +74,952,365.13 | 0 |
| 시은채 | +82,747,087.64 | +82,747,087.64 | 0 |
| 여전채 | +25,650,816.60 | +25,650,816.60 | 0 |
| 회사채 | +15,275,636.00 | +15,275,636.00 | 0 |
| IRS | −99,011,119.54 | −99,011,119.54 | 0 |
| 합계 | +180,505,460.79 | +180,505,460.79 | −3.0e-8 (float noise, « 1k display precision) |

The formerly invisible risk is now on screen: 국고채's entire +29,278k sits at 4Y, 통안채's +1,007k at 1.5Y, and the IRS row's hidden-bucket mass (the old "−12,255k discrepancy") is drawn in its columns. In the wide screenshot the single-bucket rows make cell-sum = Total visually self-evident.

**Tests** (`pvbp-sensitivity-table.test.tsx`, 5/5): FE column set == backend bucket set (order included), per-row reconciliation at payload AND rendered level (parsed cell text sums equal the parsed Total), formerly hidden cells rendered at their exact positions, row order, dead-man switch (synthetic 17th bucket → named disclosure).

## 6. Screenshots & evidence

All in this session's scratchpad `C:\Users\infomax\AppData\Local\Temp\claude\C--Users-infomax\07f929af-de1a-4b30-8c4f-ac3e56971398\scratchpad\`:

- `s2_normal_home.png` — Home with charts + KPI ribbon (zero drift) + **period PnL ribbon** (WTD +406.5M vs 2026-07-10 · MTD +3.04B vs 2026-06-30 · YTD −10.57B vs 2025-12-31, caveat beneath) + PVBP matrix at 1920px (horizontal scroll engaged).
- `s2_stripped_home.png` — the hardened empty-state notice (cause + remedy) from the date-stripped seed; ribbon intact, charts and period ribbon correctly absent.
- `s2_wide_pvbp_panel.png`, `s2_wide_home.png` — all 16 tenor columns + Total unclipped at 2960px; 국고채/통안채/IRS rows show cell-sum = Total.
- `s2_normal_evidence.json`, `s2_stripped_evidence.json`, `s2_wide_evidence.json` — rendered-state assertions, live `period-pnl` payload, per-row PVBP reconciliation, **zero console errors / zero failed responses in every pass** (the known `/api/trades` 500 never fires on Home).
- `seed_normal.json` / `seed_stripped.json` / `upload_response.json` — the byte-faithful seed built through the production upload path (686 positions: 273 bonds — 273/273 dated — + 413 IRS) against this session's scratch `Data/` copy.

## 7. Files touched per task

| Commit | Files |
|---|---|
| BE `5684094` (Task 2) | `irs_pricer/api/models.py`, `irs_pricer/api/routers/portfolio_analytics.py`, `irs_pricer/services/allocation_history_service.py`, `irs_pricer/services/portfolio_analytics_service.py`, `tests/test_period_pnl.py` (new), `tests/test_portfolio_analytics_api.py` |
| FE `d01ca9a` (Task 1) | `src/features/home/portfolio-overview.tsx`, `src/features/home/portfolio-overview.test.tsx`, `src/hooks/use-allocation-history.ts` |
| FE `be9067e` (Task 2) | `src/features/home/book-daily-pnl-table.tsx`, `src/features/home/book-daily-pnl-table.test.tsx` (new), `src/hooks/use-period-pnl.ts` (new), `src/hooks/use-allocation-history.ts`, `src/lib/api-client.ts`, `src/lib/api-types.ts` |
| FE `14cdfee` (Task 3) | `src/features/home/pvbp-sensitivity-table.tsx`, `src/features/home/pvbp-sensitivity-table.test.tsx` (new) |

**Session-5 scope discipline: held.** No commit touches `tokens.css`, `globals.css`, any `features/simulation/*` file, or the trades-source wiring (verified with `git show --name-only` on all four commits). One blemish: the FE mainline carried a dirty `.impeccable/hook.cache.json` (design-tool cache) into the worktree, and it rode along in the three FE commits — content-free for the app, safe to keep or drop at merge time.

## 8. Open questions

1. **IRS in period PnL** — the figures are bond-only, matching both the 평가금액 basis (IRS has no evaluation_amount) and the allocation charts' revaluation machinery. Including IRS would need a curve bootstrap per baseline date (different cost structure) and a decision on what "period PnL" means for a swap entered mid-period. The response shape wouldn't change.
2. **Per-book period rows** — the payload already carries them; the ribbon shows Total only. Worth a drill-in (tooltip or expandable) if the owner wants per-book WTD/MTD/YTD.
3. **Label semantics** — figures are "vs the last business day of the prior week/month/year" per the task spec, labelled WTD/MTD/YTD. If the desk reads "WTD" as strictly "since this week's Monday open", the label (not the math) may want adjusting.
4. **Model-NPV basis** — the period figures difference two model revaluations (necessarily, for the reconciliation identity). The model's V(current) over the 230 included bonds is ~3.21조 vs the ribbon's 3.76조 workbook 평가금액 (whole book, 민평 valuations) — the levels are not meant to tie; only the *changes* are meaningful. Documented in `build_period_pnl`.
5. *(Carried, N-4)* 43 of 273 bonds are matured as of 2026-07-15 (the workbook's as-of lags) and are correctly excluded from `included_positions`; refreshing the workbook restores the full denominator.
6. Integration: merge `s2/home-analytics` (both repos) after Session 5 lands; file sets are disjoint from Session 5's charter, so an ort merge should be clean. Worktrees `wt-s2-fe` / `wt-s2-be` are left in place for the integrator.
