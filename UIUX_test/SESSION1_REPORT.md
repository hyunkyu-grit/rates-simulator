# SESSION1_REPORT — Data Intake Recovery (F-01 + S2 + Convexity Removal)

**Session facts.** Executed 2026-07-15 against `UIUX_test` (`feat/simulation-migration`) and `IRS Pricer_Mock` (`v2`), building on the uncommitted F-01 working-tree changes as instructed. All verification ran against **this session's own server instances** (uvicorn on **:8100**, no `--reload`), never the shared `:8000`; the only use of the already-running `:3000` dev server was stateless page serving for the browser check, with every `/api/*` request re-routed in-browser to `:8100` (a second `next dev`/`next build` in the same directory would have contended on `.next` with the parallel session, so `next build` ran in a detached git worktree that has since been removed). All servers this session started have been shut down.

---

## ⚠️ USER ACTION REQUIRED

**Re-run Process Files on the Upload page.** The `bond-positions` localStorage store persists the pre-fix rows — all 273 bonds with `issueDate: ""` / `maturityDate: ""` — and nothing server-side can touch it. Until you re-upload the four files, the Portfolio grid keeps showing em-dashes and the Home allocation charts stay hidden. One pass through Upload → *Process and Enter Dashboard* rewrites the store and both screens light up (verified end-to-end below).

---

## Task 1 — F-01: upload file-lock fix — landed

The in-flight working-tree changes were complete and correct as found; they were reviewed, tested, and committed unchanged (nothing needed finishing). What they do:

- **Backend** (`irs_pricer/services/upload_service.py`): byte-identical files are skipped entirely (`_is_unchanged` — re-picking the live files is the normal path, and it's the one case retry can never win because the browser's own in-flight request holds the lock); transient locks are retried around `os.replace` with backoff (`_replace_with_retry`); a held lock rolls back already-replaced files via hard-linked `.bak` backups and surfaces as `FileLockedError` with a Korean user-facing message reported **on the specific slot**, not a catch-all 500. *(The task brief called this class `FileInUseError`; the working tree named it `FileLockedError` — kept as found.)*
- **Tests** (`tests/test_upload_commit.py`, 12 tests): simulate the Windows lock (`PermissionError(5, "액세스가 거부되었습니다")`, the WinError-5 shape), and assert the retry path (`test_commit_rides_out_a_transient_lock`), the terminal per-slot Korean error message (`test_a_held_lock_raises_against_the_file_it_is_about`, `test_process_upload_reports_a_lock_on_its_own_slot`), rollback, unchanged-skip, and no-leftover-files invariants.
- **Frontend** (`src/app/upload/page.tsx`): request-level failures render once as a form-level notice instead of being smeared as four identical per-file errors; slots return to `selected`.

| Commit | Repo | |
|---|---|---|
| `73244dc` | IRS Pricer_Mock | `fix(upload): survive Windows file locks in the commit step (F-01)` |
| `d91bf4f` | UIUX_test | `fix(upload): report request-level failures once, not across all four slots (F-01)` |

Live confirmation: the E2E upload below went through this exact code against the live `Data/` directory — all four files byte-identical, all four skipped (no rewrite, no lock error), `success: true`.

## Task 2 — S2 backend: bond static params — landed as `951a58c` (IRS Pricer_Mock)

`irs_pricer/loaders/portfolio.py::_parse_bond_row` now extracts:

- `발행일자` → **both** `issue_date` and `start_date`; `만기일자` → `maturity_date`. Cells are apostrophe-prefixed text (`'2026-11-22`); the new `_to_text_date` strips the prefix and parses strictly — garbage becomes `None`, never a wrong date, and a genuinely blank cell stays `None` with no validation error (blank-not-zero preserved). Real date cells also pass through, should a future export drop the text formatting.
- `표면이율` → `coupon_rate` (percent, e.g. `2.5`), `신용등급` → `rating` (blank → `None`).
- `payment_frequency` deliberately left unset (see Open Questions).
- IRS rows carry the three new keys as `None`, preserving the loader's uniform-key-set contract.

Tests (`tests/test_portfolio_loader.py`, 7 tests): the example instrument `산업금융채권 25신이0106-0522-1` → `issue_date=2025-05-22`, `maturity_date=2026-11-22`, `coupon_rate=2.5`, `rating="AAA"` (both lots); the date-populated count is held to **the sheet's own dated-row count** (273 dated of 273 rows for the current file), not a magic number; apostrophe stripping, five malformed-date-to-None cases, blank-row Optional contract, and real-datetime passthrough.

## Task 3 — S2 frontend: bond mapping — landed as `895fd09` (UIUX_test)

In `src/app/upload/page.tsx` (on top of the in-flight F-01 changes): `issueDate ← p.issue_date` (was `p.start_date`), `maturityDate ← p.maturity_date` (unchanged), and — since `BondPosition` already has the fields, no type widening — `couponRate ← p.coupon_rate` (was `fixed_rate*100`, perpetually 0 for bonds) and `rating ← p.rating` (was hardcoded `null`). `paymentFrequency` keeps its client-side sector convention.

### End-to-end payload evidence (example row, real workbook through the real endpoint)

`POST /api/upload/market-data` on `:8100` with the four real files → HTTP 200, `success: true`, 273 bonds + 413 IRS. Example bond, **before** (from DIAGNOSIS_REPORT.md's reproduction) → **after** (this session):

```json
// BEFORE                                         // AFTER
"start_date": null,                               "start_date": "2025-05-22",
"maturity_date": null,                            "maturity_date": "2026-11-22",
"issue_date": null,                               "issue_date": "2025-05-22",
"coupon_rate": null,                              "coupon_rate": 2.5,
"payment_frequency": null,                        "payment_frequency": null,   // owner decision
"rating": null                                    "rating": "AAA"
```

Across the payload: **273/273** bonds carry `issue_date`+`start_date`+`maturity_date`, **273/273** `coupon_rate`, **263/273** `rating` (the 10 without are unrated 국고채/통안채 rows — correct `None`s). All other fields byte-identical to before (`pvbp: 1318754.8134`, `tenor_bucket: "9M"`, …).

### Browser verification (headless Chromium, full real flow)

Drove the actual journey — Upload page, real file inputs, *Process and Enter Dashboard* — against `:8100`:

- **Store**: `bond-positions` readback after upload: 273 bonds, **273 with non-empty `issueDate`+`maturityDate`**; example row `{"issueDate": "2025-05-22", "maturityDate": "2026-11-22", "couponRate": 2.5, "rating": "AAA", ...}`.
- **/portfolio**: the example row's details panel renders **Effective Date "May 22, 2025" / Maturity Date "Nov 22, 2026"** — em-dashes gone (screenshot `portfolio_after_fix.png` in scratchpad).
- **/home (S3)**: both allocation charts (**섹터 배분 / 만기 배분**) render with all five snapshots (Last Year-End 2025-12-31 → Current 2026-07-15) — **zero chart-code changes**, exactly as the diagnosis predicted: the `useAllocationHistory` schedulability filter now passes 273/273 (screenshot `home_after_fix.png`).

## Task 4 — Convexity removal — landed as `95fe074` (UIUX_test)

Removed: the details-panel `Convexity —` row (`details-panel.tsx`), the `CONVEXITY` grid column (`columns.tsx`), the three `convexity: 0` literals (`use-portfolio-positions.ts`), and the `convexity: number` field (`types/portfolio.ts`). `tsc --noEmit` clean after removal; no test referenced the field.

- **Backend**: nothing to remove — a repo-wide search confirmed `ParsedPositionOut` (and the whole of IRS Pricer_Mock) never had a convexity field.
- **Left alone**: `src/mocks/pricer.ts` computes its own mock "Convexity" metric, consumed only by `src/features/simulation/pricer-page.tsx` — that is not `Position.convexity`, and `features/simulation/` is owned by the parallel session (out of scope by instruction).

## Verification gates (all green)

**Backend pytest** (full suite, includes the 12 F-01 + 7 loader tests):

```
228 passed, 4 xfailed, 1 warning in 3.00s
```

**FE `tsc --noEmit`**: clean (no output, exit 0).

**FE vitest**:

```
Test Files  10 passed (10)
     Tests  81 passed (81)
  Duration  1.78s
```

**FE `next build`** (in an isolated worktree at `95fe074`, so the running dev server's `.next` was untouched):

```
✓ Compiled successfully in 4.3s
  Finished TypeScript in 5.2s
✓ Generating static pages using 14 workers (13/13) in 731ms
Route (app): / /home /portfolio /simulation /upload ... (13 routes, all ○ Static)
```

## Files touched per task

| Task | Repo | Files | Commit |
|---|---|---|---|
| 1 (F-01 BE) | IRS Pricer_Mock | `irs_pricer/services/upload_service.py`, `tests/test_upload_commit.py` (new) | `73244dc` |
| 1 (F-01 FE) | UIUX_test | `src/app/upload/page.tsx` | `d91bf4f` |
| 2 (S2 BE) | IRS Pricer_Mock | `irs_pricer/loaders/portfolio.py`, `tests/test_portfolio_loader.py` (new) | `951a58c` |
| 3 (S2 FE) | UIUX_test | `src/app/upload/page.tsx` | `895fd09` |
| 4 (convexity) | UIUX_test | `src/types/portfolio.ts`, `src/features/portfolio/details-panel.tsx`, `src/features/portfolio/columns.tsx`, `src/features/portfolio/use-portfolio-positions.ts` | `95fe074` |

Untouched by instruction: `globals.css`, everything under `features/simulation/`, all backend routers except upload. `.impeccable/hook.cache.json`'s working-tree modification was left uncommitted (tool cache, not owned by this session).

## Open questions (owner decisions)

1. **`payment_frequency`** — still not extracted server-side (the sheet carries no such column); the frontend applies the sector convention (국고채/통안채 → 2, else → 4) at mapping time. If the convention should live in the backend instead — e.g. so `book-daily-pnl`'s bond revaluation can build coupon schedules without a frontend round-trip — that's a one-line follow-up in `_parse_bond_row`, but it bakes a booking convention into parsed data and needs an owner sign-off.
2. **BE convexity field** — moot: the backend never had one. No follow-up.
3. *(Noted in passing, unchanged from DIAGNOSIS_REPORT.md: the `/api/trades` 500 from the missing `trade_specification` MySQL table still fires twice per Portfolio load; it predates this session and is outside its scope.)*
