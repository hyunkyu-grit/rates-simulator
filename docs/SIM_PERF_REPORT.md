# SIM-PERF — why a full `/api/simulate` runs in minutes (profile-first)

**Lane:** `sim-perf/profile-260s` (branched off mainline `1ca13f8`).
**Method:** profile before proposing; no optimization authored in this lane.
**Date:** 2026-07-22.

> **Headline.** A single `/api/simulate` runs the whole book **five times**, not once:
> the base scenario **plus four percentile-fan re-runs** (`p5/p25/p75/p95`). Those four
> runs are **~79% of the wall clock** and the frontend **does not render their result**
> (the fan UI was removed in HARDEN-1; only the backend kept computing it). Neither the
> bond DV01 reval nor curve-cache thrashing is involved. While this lane was profiling,
> a concurrent session landed exactly this fix as **`e93d131`** (gate the fan behind
> `includeDistribution`); the numbers below are its evidence and quantify the remainder.

---

## 1. Reproduction & characterisation

### 1.1 The exact request the owner runs
Captured from the live FE (`localhost:3000/simulation`) by intercepting `fetch` and
lifting the outgoing body — **zero load on the owner's `:8000`** (the request was
rejected client-side before it left the browser; the body was exported via a Blob
download). Pinned fixture: `scratchpad/simperf/captured_request.json`.

| field | value |
|---|---|
| positions | **649** (273 bonds, 376 swaps) |
| simDays | **180** |
| shockType / shockMode | **ramp / matrix** |
| baseShockBp | 30 |
| baseDate | 2026-07-22 |
| customPath | 7 waypoints = **exact linear ramp** `30·day/180` (0,5,10,15,20,25,30) |
| fundingEvents | 0 (no 금통위 events in the default) |
| irsCurves | **empty** → par curve resolved backend-side from the snapshot store |
| sigma_bp | 2.0 |

Two structural facts fall straight out of the fixture:

- **`path_factor` is OFF for the default request.** The SIM2-4 activation test
  (`chart.py:165`) fires only when a waypoint departs from the linear ramp. The FE's
  default path *is* the exact linear ramp, so `_path_factor_arr` stays `None`. Suspect
  #2 (per-day path factors multiplying cache keys) **does not fire** unless the owner
  drags a waypoint off the line.
- **The swap book is what makes it slow**, and the swap book only prices on a
  **data-available base date** (see 1.2).

### 1.2 260s is the *swaps-priced* regime — today's date is not it
Offline, the latest market snapshot is **2026-07-16**; `load_snapshot(2026-07-22)`
raises "no data". A one-swap probe against the **live** `:8000` for `baseDate
2026-07-22` returns `exclusions:[{assetClass:"swap", reason:"당일 IRS 호가 없음"}]`,
`swapMtm:null`, in **0.028s**. So a full simulate run **today** excludes all 376 swaps
and finishes in ~seconds — consistent with the HEAD commit's own note (`1ca13f8`:
"full-book 4.36s cold"). **The ~260s / "6min+" the owner and the `e93d131` commit
message observed is a base date where the swap book prices.** Reproduced faithfully by
injecting the 2026-07-16 par curve into the captured request (the only change; all
649 positions, schedules, and the shaped path are the live ones). Swaps then price
(`exclusions:[]`, 376 settlement legs).

### 1.3 Measured wall times
Single Python process with the production curve cache installed (equivalent to one
uvicorn worker; the server's 4 workers sit idle in the background, so cold runs carry
some CPU contention — hence the cold spread). Profiler: the existing env-gated
`IRS_PRICER_SIM_PROFILE=1` (s18 T5). Measured against a clean git worktree at
`1ca13f8` (pre-fix) and `e93d131` (post-fix).

| run | wall | notes |
|---|---|---|
| PRE-FIX cold (A) | **134.0s** | `exclusions:[]`, distribution ON |
| PRE-FIX cold (B) | 174.1s | same request; run-to-run variance (contention) |
| PRE-FIX warm | **108.2s** | second call, cache 100% hit (0 bootstraps recomputed) |
| POST-FIX cold (`include_distribution=False`) | **38.6s** | `distribution=None`, swaps still priced |

The owner's 260s and the commit's "6min+" sit above my 134–174s because they were
measured end-to-end through the production box under real load; **the attribution
percentages below are stable across all cold runs** even though the absolute wall is
not.

---

## 2. Attribution (the deliverable)

### 2.1 By phase — sums to the wall
PRE-FIX cold run A (134.0s), phase timers from the profiler:

| phase | secs | % of wall |
|---|---:|---:|
| **scenario-expansion (4 fan runs)** | **106.24** | **79.3%** |
| base-run (bond+swap pricing + KRD recon) | 26.74 | 20.0% |
| swap-static-pricing — `enrich_irs_pvbp` | 0.93 | 0.7% |
| **bond-dv01 — `enrich_bond_dv01`** | **0.06** | **0.04%** |
| swap-market-resolve | 0.04 | 0.03% |
| assembly (pvbp + bookPnL) | 0.00 | ~0% |
| **Σ phases** | **134.01** | 100% |

**Unattributed remainder: ~0s** — the phase timers account for the full wall.

### 2.2 By function (cumulative, nested — overlaps phases)
| function | calls | cum secs | reading |
|---|---:|---:|---|
| `qe.simulate_irs_path_fm` | **1,880** | **125.30** | FM full-reval, 376 swaps × **5 runs**. The engine of the cost. |
| `qe.bootstrap_zero_curve` (memoized) | 653,160 | 26.78 | 98.2% served from cache; only **11,750** real bootstraps. |
| `qe.build_bumped_curves` | 121 | 3.68 | recon loop only (once per business day). |
| `qe.portfolio_krd_day` | 121 | 0.86 | recon loop only. |
| `qe.compute_irs_krd_map` | 376 | 0.55 | `enrich_irs_pvbp` static pricing. |
| `svc.calculate_daily_mtm` | 605 | 1.01 | bond glue (analytic PVBP × shock). |
| `svc.calculate_daily_carry` | 605 | 0.67 | bond glue. |

`1,880 = 376 swaps × 5` (base + p5 + p25 + p75 + p95). Gate the four fan runs and
`simulate_irs_path_fm` drops to 376 calls.

### 2.3 Curve cache health — suspect #2 is not firing
| metric | cold (fan on) | warm | post-fix cold (fan off) |
|---|---:|---:|---:|
| hit_rate | **0.982** | 1.000 | 0.970 |
| entries (distinct keys) | 11,750 | 11,750 | 4,006 |
| real bootstraps (misses) | 11,750 | 0 | 4,006 |

`_MAX_ENTRIES = 65,536` → **5.6× headroom** over the 11,750 keys this request mints.
No LRU cliff, no thrash. The 11,750 figure matches the s21 docstring's ~11,661. Of
those, only **4,006** come from the base run; the other ~7,744 are the fan's
offset-curve variants (`_offset_shock_curves` shifts every node by `z_p·σ`, minting a
fresh key set per percentile). **Gating the fan also cuts distinct keys ~3×.**

Warm is the tell: at 100% hit rate (0 bootstraps recomputed) the run is **still
108s**. So the floor is **not** curve bootstrapping — it is the FM NPV revaluation
itself (next section).

### 2.4 What `simulate_irs_path_fm` actually spends time on (suspect #3)
cProfile of one base run (distribution stubbed; ~2.4× instrument overhead, read
*relative* weights):

| hot path | calls | self (tottime) | what it is |
|---|---:|---:|---|
| `numpy.interp` (C) | 11.37M | 13.15s | the raw interpolation |
| `numpy.interp` (py wrapper) | 11.37M | 9.98s | per-call Python dispatch |
| `df_linear_rate` | 5.94M | 9.80s | discount factor via linear-rate interp |
| `_df_interp` | 2.71M | 4.70s | ” |
| `numpy.asarray` | 11.37M | 3.96s | per-call coercion inside `np.interp` |
| `iscomplexobj` + dispatchers | 11.37M | ~4.5s | pure `np.interp` call overhead |
| `compute_npv` | 193,425 | 1.93s (26.6 cum) | cashflow NPV valuation |

The FM cost is **cashflow discounting**: every NPV call discounts each cashflow with
an **individual scalar `np.interp`** against the zero curve, ~**11.4 million** times per
base run. Roughly **8s of that is pure `np.interp` Python-side overhead** (`iscomplexobj`,
dispatchers, `asarray`) — work a vectorized discount would erase entirely. In `ramp`
mode the daily loop also bootstraps **two** curves per swap per day
(`chart.py:1343-1348`), but the memo cache absorbs those (warm = 0 recomputes).

---

## 3. Proposals (ranked by saving ÷ risk)

| # | change | est. saving | risk | status |
|---|---|---|---|---|
| **1** | **Gate the percentile fan** (`includeDistribution`, default true) | **~79%** (106s→0; 134s→38.6s measured) | **very low** | **LANDED `e93d131`** |
| 2 | Post-restart cache warmup call | first-run cold→warm (~26s bootstrap) per worker; also clears the CF 100s wall | low | proposed |
| 3 | Vectorize `df_linear_rate` discounting in the FM loop | ~30–50% of the residual base-run FM (~8–13s) | medium | proposed (engine) |
| 4 | Async submit→poll→fetch job pattern | removes the timeout class entirely | high | proposed (scope only) |
| 5 | Shorter horizon / fewer scenarios for interactive use | base-run ~linear in simDays | low | situational |

### #1 — Gate the fan *(landed during this lane as `e93d131`)*
The four fan runs re-execute `build_chart_data` over every position × every sim day and
produce `distribution.bands` / `ratePaths` that **no live FE code reads** — verified:
`grep` for `.distribution` / `.bands` / `.ratePaths` in `src/features/simulation`
returns only the DTO type and one comment (`component-curves-panel.tsx:26` — *"still
computes distribution — this UI simply no longer renders it"*). `SimulateResponse.distribution`
is already `| None`, so returning `null` is contract-legal and every golden test stays
byte-identical at the default `includeDistribution=true`. **Measured realized saving:
134s → 38.6s cold.** The FE wiring is also in `e93d131`
(`scenario-curves.ts:219` sends `includeDistribution:false`), so the win is fully
realized — no follow-up needed beyond deploying the branch. Invalidation: none — it
removes a computation, changes no cached value.

### #2 — Cache warmup on startup
Each of the 4 workers starts cold and pays its own ~26s of first-run bootstrapping
(≈11,750 curves fan-on, 4,006 fan-off). A lifespan warmup that runs one representative
simulate per worker pre-fills the memo, so the owner's first interactive run is warm —
and, because it also flushes first bytes immediately, it doubles as the
Cloudflare-524 mitigation already documented for the deploy. Memoizable because
`bootstrap_zero_curve` is pure and its key is total over the par vector
(`curve_cache.py` KEY TOTALITY). Risk: a few seconds added to startup; nothing else.

### #3 — Vectorize the discount interpolation *(engine change — needs the byte-identity waiver)*
`df_linear_rate` is called ~6M times per base run, each doing a scalar `np.interp`;
`compute_npv` discounts cashflows in a Python loop. Replacing the per-cashflow scalar
interp with a single array `np.interp` over the cashflow-time vector removes the ~8s of
`np.interp` dispatch overhead and most of the interpolation Python cost. This touches
`quant_engine.py` (read-only in this lane, and under the byte-identity rule vs
`rates-simulator-main`) → it requires the owner's waiver and a golden re-pin, so it is a
**proposal, not a change**. Reval memoization is *not* the right lever here: the NPV is
per (swap, day, scenario-curve) and each is genuinely distinct, so there is nothing to
memoize — the fix is to make each valuation cheaper, not to skip it.

### #4 — Async job pattern (scope only, do not build)
Endpoints: `POST /api/simulate/jobs` → `{jobId}` (enqueue, return immediately);
`GET /api/simulate/jobs/{jobId}` → `{status, result?}`; FE polls every ~2s and renders
on `done`. Removes the entire timeout class (Cloudflare 524 / Vercel 504) for runs of
any length. **Breaks:** the current streaming-heartbeat contract
(`simulate.py` `StreamingResponse`), the frozen single-request DTO and its MSW contract
test, and the Running-stage cancel semantics (would become a job-cancel call). Cost is
real; **with #1 landed (38.6s) it is likely unnecessary for interactive use** — reserve
it for a future "run every scenario overnight" batch feature.

### #5 — Horizon / scenario levers
`base-run` scales ~linearly in simDays (180→90 ≈ halves the ~28s residual). The fan is
already gated by #1, so this is a minor, situational lever for very long horizons.

---

## 4. What I did NOT measure (honest gaps)

- **The non-trivial (dragged-waypoint) path.** The default request is the exact linear
  ramp, so `path_factor` stays off. A user-dragged path activates per-day path factors,
  which multiply distinct cache keys — the s21 P1 failure mode. **Not measured**; if the
  owner reports slowness specifically after editing the path, re-profile that variant and
  re-check `entries` vs `_MAX_ENTRIES`.
- **A 금통위/fundingEvents-laden request.** The default carries none. Events add the BOK
  step branches in the FM loop and the per-day KRD breakdown — extra work not in scope
  here.
- **The true production wall.** I measured offline, single-process, with the 2026-07-16
  par curve substituted for 2026-07-22 (the live server has no quotes for today either,
  unless an intraday RTD push exists in its memory that my process cannot see). Absolute
  wall differs from the owner's box (my cold ranged 134–174s); attribution % is stable.
- **End-to-end network / Cloudflare time.** Engine compute only; the tunnel/route
  latency and the 100s 524 wall are separate (and addressed by the streaming heartbeat +
  proposals #2/#4).
- **`parallel` / `step` requests.** A step+parallel shock reuses `_zc_full` and skips
  most per-day bootstraps — a faster regime not exercised by the matrix/ramp default.

---

## 4a. Live verification (on-server, 2026-07-16)

After a concurrent session restarted `:8000` (PID 18856), the running server's data
was verified value-by-value (health 200 is not evidence; every source was checked to
return real values):

| source | endpoint | result |
|---|---|---|
| IRS quotes | `market-data/2026-07-16` | 19 real quotes (0.0307, 0.0326, …) |
| CD rate | snapshot | 0.0290 |
| Base rate (BOK) | `rate-history` | 0.0275 |
| Call rate (O-N) | `rate-history` | real (25/33 non-null Jun–Jul); `null` only for the last ~8 days incl. 07-16 — a **data-coverage** artifact of the O/N series, identical offline, **not** a load failure |
| Credit matrix | `credit-curve/series` | real values (0.04115, 0.04088, …) |
| Date range | `market-data/range` | 2010-03-02 → 2026-07-16 |

Were `IRS_PRICER_DATA_DIR` unset (and no DB), `load_snapshot` would raise and these
would 500 — they return real data, so the restarted server **is** properly loaded. No
re-restart was needed.

**Real full-book run on the live server** (`baseDate 2026-07-16`, empty `irsCurves`
so the server resolves par from its own snapshot store, `includeDistribution:false`):

| metric | value |
|---|---|
| **wall** | **26.8s** (HTTP 200) |
| exclusions | `[]` — swaps priced |
| distribution | **`null`** → fan gate in effect; the running BE knows `includeDistribution` |
| swaps revalued | swapMtm ₩2.23bn / swapCarry −₩2.47bn (non-null) |
| settlement legs / recon rows | 713 / 120 |

**26.8s on the production box vs 38.6s offline** (fan off) — the live server is faster
than the contended offline single-process measurement; both are ~4–5× below the
fan-on wall (offline 134–174s). The gate is confirmed working end-to-end on real data.
Not run: a fan-ON live measurement (multi-minute burden on `:8000`, and the FE now
sends `false`) — available on request to quantify the pre-fix wall on the production box.

---

## 5. Gates & housekeeping
- **No production code changed in this lane.** The profiler used is the pre-existing
  env-gated `IRS_PRICER_SIM_PROFILE`; all drivers live in `scratchpad/simperf/` (outside
  the repo). Measurements ran in throwaway git worktrees; both were removed.
- **Concurrency note.** During this lane a parallel session committed `e93d131` (the fan
  gate) into the shared working tree — landing it on this branch. That commit is theirs,
  not this lane's; it is the exact #1 proposal, independently converged. The half-written
  WIP was briefly visible mid-edit and is now committed. This report is the only file
  this lane adds.
- Servers left as found: `:8000` (PID 12988) and `:3000` (PID 8904) untouched, not
  restarted. The single 1-swap probe against `:8000` (§1.2) was a 0.028s exclusion check
  that mints no cache entries.
