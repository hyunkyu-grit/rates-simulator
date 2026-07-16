# SESSION4_REPORT — Integration & End-to-End Verification

**Executed 2026-07-15, unattended.** Sessions 1 and 3 integrated, services restarted without `--reload`, and the owner's full checklist verified in a headless browser against a byte-faithful upload seed (merged parser on `Data/Portfolio Data.xlsx` → real `ParsedPositionOut` → the upload page's exact store mappings).

## 1. Verdict: **GO** for supervised desk beta

All gates green on merged code (BE 233 passed / 4 xfailed · FE tsc clean · vitest 81/81 · `next build` clean · eslint 51, reflecting Session 3's cleanup), zero valuation drift against every pre-fix baseline number, all three prior fixes verified live through the production path, no new console/network errors on any screen, and the one thing Session 3 could not test — `/api/simulate` through the real `:3000 → :8000` rewrite — passing. Evidence index: screenshots `s4_home.png`, `s4_portfolio_details.png`, `s4_simulation.png`, `s4_rates-history.png`, `s4_entry-signals.png`; data `s4_evidence.json`, `s4_allocation_summary.json`, `s4_pvbp_summary.json`, `s4_irs_row.json`, `s4_bond_tenor_cells.json`, `s4_f01_result.json` — all in this session's scratchpad: `C:\Users\infomax\AppData\Local\Temp\claude\C--Users-infomax\4540cbad-1581-47a1-853c-682169ab0734\scratchpad\`.

## 2. Integration record

**Preconditions:** both session reports present with green gates; BE tree clean; FE tree carried only the `.impeccable/hook.cache.json` tool cache + untracked reports. Pass.

| Repo | Merge | Result |
|---|---|---|
| IRS Pricer_Mock (`v2`) | `s3/simulate-port` (2 commits) → merge commit **`da60888`** | Clean ort merge, zero conflicts — file sets fully disjoint (verified before merging) |
| UIUX_test (`feat/simulation-migration`) | `s3/simulation-style` (2 commits) → merge commit **`290bdd4`** | Clean ort merge, zero conflicts — disjoint |

Session-1-first ordering held by construction: S1's `951a58c`/`895fd09`/`95fe074` were already on the mainlines; S3's branches forked from S1's F-01 commits (`73244dc`/`d91bf4f`).

**Scope discipline: held, both sessions.** Every commit's actual file list (`git show --name-only`) matches its report's declaration exactly; no commit from either session touches the other's forbidden files (S1 never entered `features/simulation/`/`globals.css`; S3 never touched `upload/page.tsx`, `loaders/portfolio.py`, `upload_service.py`, or portfolio grid/details). The two S3 worktrees were removed after merging.

**F-17 restart:** the old `--reload` uvicorn demonstrated its failure mode on the way out — killing parents 8124/26988 left orphaned `multiprocessing.spawn` children still serving `:8000` (fresh child spawned 14:10, owned by a dead PID). Orphans killed; new start scripts written and used: `IRS Pricer_Mock/start-backend.ps1` (uvicorn `--host 127.0.0.1 --port 8000`, **no reload**) and `UIUX_test/start-frontend.ps1` (`pnpm dev`; production alternative `pnpm build; pnpm start` noted in the script). Both services confirmed: `/api/health` 200, FE 200.

## 3. Verification table (owner's checklist, automated)

Baseline = DIAGNOSIS_REPORT.md reproduction values. Seed = 273 bonds + 413 IRS through the merged parser (686 parsed).

| # | Check | Expected | Observed | Evidence |
|---|---|---|---|---|
| 3.1 | S2 dates on example row | Effective 2025-05-22 / Maturity 2026-11-22 | **Pass** — panel shows May 22, 2025 / Nov 22, 2026 | `s4_portfolio_details.png` |
| 3.1 | Date-populated bond count | 273/273 | **Pass** — 273/273 at payload level AND in the store readback | seed build log, `s4_evidence.json` |
| 3.2 | Example-row field regression | DV01 1,318,754.8134 · eval 19,990,220,000 · 9M · 2.789 | **Pass** — payload byte-exact (pvbp 1318754.8134, 199.9022억, 9M, 2.789, coupon 2.5, AAA); panel renders DV01 1,318,755 / 9M / 2.7890% (the text-scrape flag `entry_2789:false` in s4_evidence.json is an artifact of PriceDisplay splitting digits into big-figure spans — the screenshot shows 2.7890% plainly) | `s4_portfolio_details.png` |
| 3.2 | Aggregate invariants | 273 bonds · 3.76조 / 3.78조 / 3.011% / 0.48Y | **Pass — zero drift**: ribbon renders exactly 평가금액 3.76조 · 액면금액 3.78조 · 평균 YTM 3.011% · 헷지 듀레이션 0.48 Y · 2026-07-15 close · RP Fund | `s4_home.png` |
| 3.3 | S3 allocation charts | Render, keys from holdings, 100% sums | **Pass** — both 섹터/만기 배분 render, 5 snapshots each; sectors: 시은채 29.7% · 특은채 27.0% · 공사채 17.0% · **국고채 14.6%** · 여전채 6.6% · 회사채 4.7% · **통안채 0.4%** (both present, answering the owner's question); every snapshot row sums to exactly 100.00; `unpriceablePositions: 0`; zero chart-code changes | `s4_home.png`, `s4_allocation_summary.json` |
| 3.4 | S1 through the real path | 200 via Next rewrite; panels populate | **Pass** — clicked 시뮬레이션 실행 headlessly on `:3000`; `POST /api/simulate` → **200 through the production rewrite** (the check S3 deferred); Results: 채권 MTM −179,174만 / Total Return −3,214,277만 on the full 273-bond book; Distribution painted; restyled Button/Input/Slider visible | `s4_simulation.png` |
| 3.5 | Convexity gone | No row; tsc clean | **Pass** — details panel has no Convexity field (Notional → Fixed/Strike → DV01 → Cashflow); `tsc --noEmit` clean | `s4_portfolio_details.png` |
| 3.6 | F-01 holds | Suite + live lock if feasible | **Pass** — 12 upload-commit tests in the merged suite; PLUS a live exercise: throwaway backend (`:8010`, `IRS_PRICER_DATA_DIR`=scratch copy), BOK file mutated so it must be replaced, destination handle held open across the replace window (locked → `.tmp` at 13.46s → released 13.91s) → **HTTP 200, success:true, all slots ready, file restored to original bytes, no `.tmp`/`.bak` leftovers** — the transient-retry path survived a real Windows lock | `s4_f01_result.json` |
| 3.7 | Suite gates on merged code | All green | **Pass** — BE `pytest tests`: **233 passed, 4 xfailed**; FE `tsc` clean; vitest **81/81** (contract test unchanged); `next build` at `290bdd4` in a detached worktree: ✓ compiled, 13/13 pages; `eslint src`: **51 problems (24 errors / 27 warnings)** = Session 3's post-deletion count exactly | gate logs |
| 3.8 | PVBP matrix reconciliation | Bond side heals; IRS gap persists | **Explained, not healed — see finding N-1**: at the **API level the matrix reconciles exactly** (every sector row's bucket cells sum to its Total, residual 0, IRS included). The rendered table is **unchanged from baseline by construction**: it draws 9 of 16 tenor columns, and the hidden seven (1D·9M·1.5Y·4Y·6Y·8Y·9Y) hold **+178,554k** of the +180,505k total — visible cells still sum to +1,952k (baseline +1,953k, Δ=rounding). The date fix could never move this table: the endpoint prices off pvbp/remaining_days, not dates. 국고채 (29,278k, all at hidden 4Y) and 통안채 (1,007k, all at hidden 1.5Y) are *in* the data but invisible in the drawn columns. The **IRS −12,255k "discrepancy" reproduces exactly as the sum of the seven hidden IRS cells (+12,255.4k)** — a presentation subset, not a sign error; nothing material to F-04 at this surface. The table already footnotes the gap on screen ("Total includes +178,554k from tenor buckets not shown…") | `s4_pvbp_summary.json`, `s4_irs_row.json`, `s4_bond_tenor_cells.json`, `s4_home.png` |
| 3.9 | Known-issue sweep | /api/trades 500 expected; no new errors | **Pass** — `/api/trades` still 500 ×2 on Portfolio (known, decision pending); **zero other console or network errors** across home / portfolio / rates-history / entry-signals / simulation | `s4_evidence.json`, screenshots |

## 4. Owner's remaining actions

1. **Open the app in your own browser and re-run Process Files once** (Upload → Process and Enter Dashboard). Your browser's localStorage still holds the pre-fix rows with empty dates; the headless verification cannot write to your Chrome profile. One pass rewrites the store; Portfolio dates, Home charts, and Simulation all light up (verified end-to-end here).
2. **Glance at the screenshots** (paths in §1).
3. **Three pending decisions**, unchanged: canonical dockview panel surface (Home `#1e1e1e` vs Simulation `--bg-surface`), the `/api/trades` MySQL table (apply alembic or drop the DB-trades source), and the DESIGN.md accent-token doc drift (`#3B82F6` vs live `#137CBD`).
4. *(Carried from Session 1, unchanged)*: whether `payment_frequency` should move server-side.

Nothing new requires owner action; services are running via the new no-reload scripts.

## 5. New findings (documented, deliberately not patched)

| # | Severity | Finding |
|---|---|---|
| N-1 | **P2 (presentation)** | The PVBP matrix's 9-column tenor subset hides 98.9% of bond KRD mass (bond risk concentrates at 9M/1.5Y/4Y — all hidden columns), so 국고채/통안채 rows read as all-dash and the drawn cells sum to +1,952k of a +180,505k total. The component discloses the gap in a footnote, but the column set undersells the bond book; consider adding 9M/1.5Y/4Y columns (or re-bucketing into the drawn set). This also **falsifies the working hypothesis** that the S2 date fix would heal the matrix — the endpoint never consumed dates. |
| N-2 | **P2→doc (downgrade of suspected P1)** | The "IRS bucket sum ~12,255k more negative than Total" prior finding is *exactly* the hidden-column arithmetic (hidden IRS cells sum to +12,255.4k); at the API level every row, IRS included, reconciles with zero residual. No numeric evidence of an F-04 sign error in this surface — F-04 survives only as the documented dual-sign-convention naming risk. |
| N-3 | **P3 (wiring gap)** | Bond details still show "No cashflows.": `/api/portfolio/bond-cashflows` has no consumer — the details panel only prices manual IRS positions (`priceQuery`), and bonds fall through to an empty table. Pre-existing, not a regression; the S2 data (dates/coupon/frequency) now makes wiring it a pure frontend task. |
| N-4 | **Info (data age)** | Allocation's `current` snapshot counts 230 of 273 positions — the workbook's 잔존일수 implies an as-of around 2026-03, so ~43 short bonds have matured by 2026-07-15 and are correctly excluded from revaluation; the chart's caveat covers 미발행 but not matured exclusions. Refreshing the workbook restores the full count. |
| N-5 | **Info (F-17 evidence)** | Killing the old `--reload` uvicorn left orphaned `multiprocessing` children holding `:8000` and answering requests under dead parent PIDs — recorded here as the concrete crash-mode rationale now baked into `start-backend.ps1`. |

*Measurement note: `s4_evidence.json`'s `entry_2789: false` and the mojibake in raw console output are text-extraction artifacts (PriceDisplay splits digits across spans; the Windows console renders UTF-8 as cp949) — the screenshots and UTF-8 JSON files are authoritative.*
