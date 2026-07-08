"""
compute_irs_npv(sim_date=...) 내부 스케줄 재구성(t_maturity - k*0.25 반복 후 반올림)이
실제 달력 기준 스케줄(IRS_Trade.pay_dates, 정답)과 어긋나는 "반올림 드리프트" 버그의
포트폴리오 전체 영향 범위를 측정한다.

이 버그는 compute_irs_krd_map(대시보드 테너별 PVBP)에서만 발현되고, compute_irs_pvbp
(대시보드 PVBP 총합)에서는 sim_date를 넘기지 않아 발현되지 않는다.

측정 방법:
  1. 각 종목의 IRS_Trade.pay_dates(정답)와, compute_irs_npv가 sim_date 기반으로
     내부 재구성하는 pay_dates_adj를 비교해 몇 개 날짜가 어긋나는지 카운트.
  2. 어긋난 종목에 대해 NPV(정답 스케줄, IRS_Trade.compute_npv) vs
     NPV(버그 스케줄, compute_irs_npv+sim_date)를 비교해 실제 금액 영향 측정.

Run: python verify_schedule_drift_impact.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from datetime import date, timedelta
import openpyxl
import quant_engine as qe

EXCEL_PATH = r"C:\Users\infomax\Desktop\vibe coding\portfolio\IRS NPV 대사\IRS대사_raw_data_par rate_v1.xlsx"
VAL_DATE = date(2026, 3, 23)


def load_par_curve(wb):
    ws = wb["par rate"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i + 1 for i, h in enumerate(headers)}
    rate_key = next(h for h in headers if h and ("mid" in str(h) or "rate" in str(h).lower()))
    curve = []
    for r in range(2, ws.max_row + 1):
        tenor_str = ws.cell(row=r, column=idx["테너"]).value
        mid = ws.cell(row=r, column=idx[rate_key]).value
        mat = ws.cell(row=r, column=idx["만기"]).value
        if tenor_str is None or mid is None or mat is None:
            continue
        t = (mat.date() - VAL_DATE).days / 365.0
        if t > 0:
            curve.append((t, float(mid) / 100.0))
    return sorted(curve, key=lambda x: x[0])


def load_irs_positions(wb):
    ws = wb["IRS"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i + 1 for i, h in enumerate(headers)}
    positions = []
    for r in range(2, ws.max_row + 1):
        name = ws.cell(row=r, column=idx["종목명"]).value
        if not name:
            continue
        maturity = ws.cell(row=r, column=idx["만기일"]).value
        start = ws.cell(row=r, column=idx["시작일"]).value
        fixed = ws.cell(row=r, column=idx["구조화쿠폰"]).value
        flt = ws.cell(row=r, column=idx["변동쿠폰"]).value
        npv_actual = ws.cell(row=r, column=idx["평가금액"]).value
        notional_r = ws.cell(row=r, column=idx["현재액면(원화)"]).value
        dir_str = ws.cell(row=r, column=idx["지급 수취"]).value
        if maturity is None or start is None or fixed is None or flt is None or notional_r is None:
            continue
        if maturity.date() <= VAL_DATE:
            continue
        if start.date() > VAL_DATE:
            continue
        raw_dir = 1 if str(dir_str).strip() == "수취" else -1
        direction = -raw_dir if notional_r < 0 else raw_dir
        notional = abs(float(notional_r))
        positions.append({
            "name": name, "start_date": start.date(), "maturity_date": maturity.date(),
            "fixed_rate_pct": float(fixed), "float_rate_pct": float(flt),
            "direction": direction, "notional": notional,
            "npv_actual": float(npv_actual) if npv_actual is not None else 0.0,
        })
    return positions


def reconstructed_schedule(t_maturity, t_next_payment, sim_date, fixed_freq=0.25):
    """compute_irs_npv 내부 로직과 동일하게 미래 지급일을 재구성 (버그 재현용)."""
    t_next = max(t_next_payment, 1 / 365)
    n_periods = round((t_maturity - t_next) / fixed_freq)
    future_pays_raw = [round(t_maturity - k * fixed_freq, 10) for k in range(n_periods - 1, -1, -1)]
    next_pay_adj = qe._next_business_day(sim_date + timedelta(days=round(t_next * 365)))
    pay_dates_adj = [qe._modfol_bd(sim_date + timedelta(days=round(t * 365))) for t in future_pays_raw]
    return [next_pay_adj] + pay_dates_adj


def main():
    wb = openpyxl.load_workbook(EXCEL_PATH, data_only=True)
    par_rates = load_par_curve(wb)
    zc = qe.bootstrap_zero_curve(par_rates)
    positions = load_irs_positions(wb)
    print(f"[로드] 유효 대사 대상: {len(positions)}건\n")

    n_affected = 0
    n_dates_mismatched_total = 0
    n_dates_total = 0
    affected_rows = []

    for p in positions:
        trade = qe.IRS_Trade(
            start_date=p["start_date"], maturity_date=p["maturity_date"],
            fixed_rate_pct=p["fixed_rate_pct"], direction=p["direction"],
            notional=p["notional"], sector="IRS",
        )
        true_sched = [d for d in trade.pay_dates if d > VAL_DATE]
        if not true_sched:
            continue
        t_maturity = (p["maturity_date"] - VAL_DATE).days / 365.0
        t_next_payment = (true_sched[0] - VAL_DATE).days / 365.0

        recon_sched = reconstructed_schedule(t_maturity, t_next_payment, VAL_DATE)

        n_dates_total += len(true_sched)
        mismatches = sum(1 for a, b in zip(true_sched, recon_sched) if a != b)
        n_dates_mismatched_total += mismatches

        if mismatches > 0:
            n_affected += 1
            # NPV 영향 측정: 정답 스케줄(IRS_Trade.compute_npv) vs 버그 스케줄(compute_irs_npv+sim_date, KRD 경로가 실제 쓰는 것)
            npv_correct = trade.compute_npv(VAL_DATE, zc, p["float_rate_pct"])
            npv_buggy = qe.compute_irs_npv(
                p["notional"], p["fixed_rate_pct"], p["direction"],
                t_maturity, t_next_payment, p["float_rate_pct"], "IRS", zc,
                sim_date=VAL_DATE, df_fn=qe.df_linear_rate,
            )
            diff = npv_buggy - npv_correct
            affected_rows.append({
                "name": p["name"], "notional": p["notional"],
                "n_mismatch": mismatches, "n_total_pay": len(true_sched),
                "npv_correct": npv_correct, "npv_buggy": npv_buggy, "diff": diff,
            })

    n = len(positions)
    print(f"=== 스케줄 재구성 반올림 드리프트 영향 범위 ===")
    print(f"전체 종목 수                    : {n}")
    print(f"영향받는 종목 수(날짜 1개 이상 틀림) : {n_affected}  ({n_affected/n*100:.1f}%)")
    print(f"전체 지급일 수                  : {n_dates_total}")
    print(f"틀린 지급일 수                  : {n_dates_mismatched_total}  ({n_dates_mismatched_total/n_dates_total*100:.1f}%)")
    print()

    if affected_rows:
        affected_rows.sort(key=lambda x: -abs(x["diff"]))
        total_diff = sum(r["diff"] for r in affected_rows)
        abs_diff_sum = sum(abs(r["diff"]) for r in affected_rows)
        mean_abs = abs_diff_sum / len(affected_rows)
        print(f"[영향받는 {len(affected_rows)}건의 NPV 영향(정답 vs KRD-map이 실제 쓰는 버그 경로)]")
        print(f"합계 차이(버그-정답)   : {total_diff:>18,.0f}")
        print(f"평균 절대 차이         : {mean_abs:>18,.0f}")
        print(f"최대 절대 차이         : {max(abs(r['diff']) for r in affected_rows):>18,.0f}")
        print()
        print(f"{'종목명':<42}{'틀린일수':>8}{'/총':>5}{'정답NPV':>16}{'버그NPV':>16}{'차이':>14}")
        print("-" * 105)
        for r in affected_rows[:20]:
            print(f"{r['name']:<42}{r['n_mismatch']:>8}{'/'+str(r['n_total_pay']):>5}"
                  f"{r['npv_correct']:>16,.0f}{r['npv_buggy']:>16,.0f}{r['diff']:>14,.0f}")


if __name__ == "__main__":
    main()
