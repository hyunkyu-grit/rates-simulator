"""
IRS NPV 대사 검증 (엑셀 출력): 사내 파생시스템 평가금액 vs 엔진 Full Revaluation NPV

일자형(실제 만기일 기반) 부트스트래핑으로 par curve를 구성하고, 아래 두 방법론을
비교한다:
  기존       : log-linear-on-DF 보간 + 평가일(VAL_DATE) 기준 할인
  병행(청산소): linear-on-rate 보간(df_linear_rate) + 결제일(익영업일) 기준 할인
KRX 원화 IRS 청산 설명자료(2019)의 "일별 무이표금리는 3개월 노드 사이 단순
선형보간" + "NPV는 평가일이 아닌 결제일(T+1) 기준 할인" 두 조항을 검증하기
위한 A/B 비교.

Run: python recon_npv_v1_excel.py
"""
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from datetime import date, timedelta
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import quant_engine as qe

EXCEL_PATH = r"C:\Users\infomax\Desktop\vibe coding\portfolio\IRS NPV 대사\IRS대사_raw_data_par rate_v1.xlsx"
VAL_DATE = date(2026, 3, 23)
SETTLE_DATE = date(2026, 3, 24)  # 익영업일(결제일) 가정
OUT_PATH = os.path.join(os.path.dirname(__file__), "irs_npv_recon_v1.xlsx")


def load_par_curve(wb) -> list[tuple[float, float]]:
    """par rate 시트: 실제 '만기' 열 달력일로 T = (만기일 - VAL_DATE).days/365 계산
    (일자형 부트스트래핑 — bootstrap_zero_curve가 이 실제 T를 기준으로 역산 스케줄을 구성)."""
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


def parse_name_start_date(name: str):
    """종목명("SEQ/CCY/YYMMDD-YYMMDD/RATE/TYPE")에서 진짜 최초 시작일을 파싱.

    파일의 '시작일' 컬럼은 롤링 종목(이미 몇 번 리셋을 거친 종목)의 경우 원래
    거래 시작일이 아니라 '현재 이자구간의 시작일'(사내 시스템이 매 분기 갱신하는
    롤링값)을 담고 있는 경우가 있다 — 예: 00000/KRW/251222-271222/2.9525/IRS/REC의
    '시작일'은 2026-03-23(현재 구간 시작)이지만 진짜 최초 시작일은 종목명의
    2025-12-22다. IRS_Trade의 ISDA Forward Generation은 '항상 원래 앵커에서
    n개월'로 raw date를 계산하므로, 롤링된 날짜를 앵커로 잘못 넣으면 그 뒤
    지급일이 하루 정도씩 밀린다(실측 확인). 종목명의 날짜가 더 신뢰할 수 있는
    앵커라 이를 우선 사용하고, 파싱 실패 시에만 파일의 '시작일'로 폴백한다.
    """
    m = re.search(r"(\d{6})-(\d{6})", name or "")
    if not m:
        return None
    try:
        y1, mo1, d1 = 2000 + int(m.group(1)[:2]), int(m.group(1)[2:4]), int(m.group(1)[4:6])
        return date(y1, mo1, d1)
    except ValueError:
        return None


def resolve_float_rate(trade, cutoff_date, file_float_rate_pct, par_rates):
    """cutoff_date(평가일 또는 결제일) 기준 current_float_rate_pct 결정.

    현재 스텁 판정 규칙(pd > cutoff_date)에 따라 "다음 지급일 중 처음 남는 것"의
    직전 지급일(=그 구간의 리셋일)이 [평가일, 결제일] 구간에 걸리면, 그 구간은
    바로 오늘/내일 새로 픽싱된 것이다. 파일의 '변동쿠폰'은 그 시점 기준 '아직
    결제되지 않은 직전 구간'의 확정값이라 리셋 전 옛 금리를 담고 있으므로,
    이 경우엔 파일 값 대신 리셋일 기준 3M par rate(직전 영업일 CD 픽싱에 해당)를
    써야 한다. (KRX 청산제도 설명자료 35p 이자락 규정과 결합 — 발견: 6/22·6/24
    지급 다수 종목에서 실측 오차 0.885~2.226% → 0.09~0.12%로 급감.)
    """
    rem = [i for i, pd in enumerate(trade.pay_dates) if pd > cutoff_date]
    if not rem:
        return file_float_rate_pct
    first_i = rem[0]
    reset_date = trade.pay_dates[first_i - 1] if first_i > 0 else trade.start_date
    if VAL_DATE <= reset_date <= SETTLE_DATE:
        closest = min(par_rates, key=lambda tr: abs(tr[0] - 0.25))
        return closest[1] * 100.0
    return file_float_rate_pct


def load_irs_positions(wb) -> list[dict]:
    ws = wb["IRS"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    idx = {h: i + 1 for i, h in enumerate(headers)}
    positions = []
    skipped_matured = 0
    skipped_incomplete = 0
    skipped_forward_start = 0
    for r in range(2, ws.max_row + 1):
        name       = ws.cell(row=r, column=idx["종목명"]).value
        if not name:
            continue
        maturity   = ws.cell(row=r, column=idx["만기일"]).value
        start      = ws.cell(row=r, column=idx["시작일"]).value
        fixed      = ws.cell(row=r, column=idx["구조화쿠폰"]).value
        flt        = ws.cell(row=r, column=idx["변동쿠폰"]).value
        npv_actual = ws.cell(row=r, column=idx["평가금액"]).value
        notional_r = ws.cell(row=r, column=idx["현재액면(원화)"]).value
        dir_str    = ws.cell(row=r, column=idx["지급 수취"]).value

        if maturity is None or start is None or fixed is None or flt is None or notional_r is None:
            skipped_incomplete += 1
            continue
        if maturity.date() <= VAL_DATE:
            skipped_matured += 1
            continue
        if start.date() > VAL_DATE:
            skipped_forward_start += 1
            continue

        raw_dir   = 1 if str(dir_str).strip() == "수취" else -1
        direction = -raw_dir if notional_r < 0 else raw_dir
        notional  = abs(float(notional_r))

        # 종목명에 내재된 진짜 최초 시작일을 스케줄 앵커로 우선 사용(파싱 실패 시
        # 파일의 '시작일'로 폴백) — 롤링 종목의 '시작일'은 현재 구간 시작일일 수 있음
        anchor_start = parse_name_start_date(name) or start.date()

        positions.append({
            "name":           name,
            "start_date":     anchor_start,
            "maturity_date":  maturity.date(),
            "fixed_rate_pct": float(fixed),
            "float_rate_pct": float(flt),
            "direction":      direction,
            "notional":       notional,
            "npv_actual":     float(npv_actual) if npv_actual is not None else 0.0,
        })
    print(f"[로드] 유효 대사 대상: {len(positions)}건  "
          f"(만기경과 제외: {skipped_matured}, 필드결측 제외: {skipped_incomplete}, "
          f"포워드스타팅 제외: {skipped_forward_start})")
    return positions


def main():
    wb = openpyxl.load_workbook(EXCEL_PATH, data_only=True)
    par_rates = load_par_curve(wb)
    print(f"[par curve] 일자형(실제 만기일 기반) {len(par_rates)}개 노드: "
          f"{[(round(t,5), round(r*100,4)) for t, r in par_rates]}")
    zc = qe.bootstrap_zero_curve(par_rates)

    positions = load_irs_positions(wb)

    results = []
    for p in positions:
        trade = qe.IRS_Trade(
            start_date     = p["start_date"],
            maturity_date  = p["maturity_date"],
            fixed_rate_pct = p["fixed_rate_pct"],
            direction      = p["direction"],
            notional       = p["notional"],
            sector         = "IRS",
        )
        # 기존: log-linear-on-DF + 평가일 기준 (실제 스케줄 pay_dates/accruals 직접 사용
        # — t_maturity/t_next_payment로부터의 날짜 재구성 근사를 건너뛰어 스케줄
        # 드리프트/스텁 오차가 원천적으로 없음)
        # 평가일에 정확히 걸리는 리셋(롤링 종목)이면 파일의 옛 변동쿠폰 대신 3M par
        # rate로 리픽싱 — resolve_float_rate 참조.
        val_float_rate = resolve_float_rate(trade, VAL_DATE, p["float_rate_pct"], par_rates)
        npv_old = qe.compute_irs_npv(
            p["notional"], p["fixed_rate_pct"], p["direction"],
            (p["maturity_date"] - VAL_DATE).days / 365.0,
            (trade.pay_dates[0] - VAL_DATE).days / 365.0,
            val_float_rate, "IRS", zc, sim_date=VAL_DATE, df_fn=qe.df,
            pay_dates=trade.pay_dates, accruals=trade.accruals,
        )
        # 병행(청산소 방식): linear-on-rate + 결제일(T+1) 기준
        # as_of_date를 별도로 안 넘김 = sim_date(SETTLE_DATE)를 현금흐름 포함여부
        # 판정에도 그대로 사용 — 결제일에 정확히 걸리는 이자교환일은 "이자락"
        # 처리로 제외한다는 KRX 청산제도 설명자료(2019) 35p "일일정산차금" 규정과
        # 일치. (이전에 as_of_date=VAL_DATE로 이 현금흐름을 억지로 살렸던 건
        # 평가일 기준에서 이미 쓰는 "당일 걸리면 제외" 규칙과 다른 잣대를 적용한
        # 실수였음 — 결제일 기준에도 동일하게 "당일 걸리면 제외"를 적용해야 함.)
        settle_float_rate = resolve_float_rate(trade, SETTLE_DATE, p["float_rate_pct"], par_rates)
        npv_new = qe.compute_irs_npv(
            p["notional"], p["fixed_rate_pct"], p["direction"],
            (p["maturity_date"] - SETTLE_DATE).days / 365.0,
            (trade.pay_dates[0] - SETTLE_DATE).days / 365.0,
            settle_float_rate, "IRS", zc, sim_date=SETTLE_DATE, df_fn=qe.df_linear_rate,
            pay_dates=trade.pay_dates, accruals=trade.accruals,
        )
        diff_old = p["npv_actual"] - npv_old
        diff_new = p["npv_actual"] - npv_new
        pct_old = (diff_old / abs(p["npv_actual"]) * 100) if abs(p["npv_actual"]) > 1 else 0.0
        pct_new = (diff_new / abs(p["npv_actual"]) * 100) if abs(p["npv_actual"]) > 1 else 0.0
        results.append({
            **p,
            "npv_model": npv_old, "diff": diff_old, "diff_pct": pct_old,
            "npv_model_new": npv_new, "diff_new": diff_new, "diff_pct_new": pct_new,
        })
    results.sort(key=lambda x: -abs(x["diff_new"]))

    n = len(results)
    total_actual = sum(r["npv_actual"] for r in results)
    total_model  = sum(r["npv_model"] for r in results)
    total_diff   = sum(r["diff"] for r in results)
    abs_diff_sum = sum(abs(r["diff"]) for r in results)
    mean_abs_diff = abs_diff_sum / n if n else 0.0
    pct_list = sorted(abs(r["diff_pct"]) for r in results)
    median_pct = pct_list[n // 2] if n else 0.0
    n_over15 = sum(1 for r in results if abs(r["diff_pct"]) > 15)

    total_model_new  = sum(r["npv_model_new"] for r in results)
    total_diff_new   = sum(r["diff_new"] for r in results)
    abs_diff_sum_new = sum(abs(r["diff_new"]) for r in results)
    mean_abs_diff_new = abs_diff_sum_new / n if n else 0.0
    pct_list_new = sorted(abs(r["diff_pct_new"]) for r in results)
    median_pct_new = pct_list_new[n // 2] if n else 0.0
    n_over15_new = sum(1 for r in results if abs(r["diff_pct_new"]) > 15)

    # ── 엑셀 작성 ────────────────────────────────────────────────────────────
    out_wb = openpyxl.Workbook()

    # 요약 시트
    ws_sum = out_wb.active
    ws_sum.title = "요약"
    bold = Font(bold=True)
    header_fill = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
    summary_rows = [
        ("평가기준일", VAL_DATE.isoformat()),
        ("검증 종목 수", n),
        ("사내 평가금액 합계", total_actual),
        ("", ""),
        ("[기존] log-linear-DF + 평가일 기준", ""),
        ("  엔진 NPV 합계", total_model),
        ("  합계 차이 (사내-엔진)", total_diff),
        ("  평균 절대오차", mean_abs_diff),
        ("  오차율(|diff%|) 중앙값", median_pct),
        ("  |diff%| > 15% 종목 수", n_over15),
        ("", ""),
        ("[병행] linear-on-rate + 결제일(T+1) 기준", ""),
        ("  엔진 NPV 합계", total_model_new),
        ("  합계 차이 (사내-엔진)", total_diff_new),
        ("  평균 절대오차", mean_abs_diff_new),
        ("  오차율(|diff%|) 중앙값", median_pct_new),
        ("  |diff%| > 15% 종목 수", n_over15_new),
    ]
    ws_sum.append(["항목", "값"])
    for cell in ws_sum[1]:
        cell.font = bold
        cell.fill = header_fill
    for row in summary_rows:
        ws_sum.append(row)
    ws_sum.column_dimensions["A"].width = 26
    ws_sum.column_dimensions["B"].width = 24
    for r in range(3, 3 + len(summary_rows)):
        c = ws_sum.cell(row=r, column=2)
        if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
            c.number_format = "#,##0"

    # 상세 시트
    ws = out_wb.create_sheet("종목별 NPV 대사")
    cols = [
        ("종목명", "name", 42, None),
        ("시작일", "start_date", 12, None),
        ("만기일", "maturity_date", 12, None),
        ("고정금리(%)", "fixed_rate_pct", 12, "0.0000"),
        ("변동금리(%)", "float_rate_pct", 12, "0.0000"),
        ("방향", "direction", 8, None),
        ("Notional", "notional", 16, "#,##0"),
        ("사내 평가금액", "npv_actual", 18, "#,##0"),
        ("[기존]엔진NPV", "npv_model", 18, "#,##0"),
        ("[기존]차이", "diff", 18, "#,##0"),
        ("[기존]차이율(%)", "diff_pct", 12, "0.00"),
        ("[병행]엔진NPV", "npv_model_new", 18, "#,##0"),
        ("[병행]차이", "diff_new", 18, "#,##0"),
        ("[병행]차이율(%)", "diff_pct_new", 12, "0.00"),
    ]
    ws.append([c[0] for c in cols])
    for cell in ws[1]:
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for r in results:
        row = []
        for _, key, _, _ in cols:
            v = r[key]
            if key == "direction":
                v = "REC" if v == 1 else "PAY"
            row.append(v)
        ws.append(row)

    for i, (_, _, width, fmt) in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
        if fmt:
            for row_idx in range(2, ws.max_row + 1):
                ws.cell(row=row_idx, column=i).number_format = fmt

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{ws.max_row}"

    out_wb.save(OUT_PATH)
    print(f"\n엑셀 저장 완료: {OUT_PATH}")
    print(f"[기존] 합계 차이: {total_diff:,.0f}  |  오차율 중앙값: {median_pct:.3f}%  |  |diff%|>15%: {n_over15}건")
    print(f"[병행] 합계 차이: {total_diff_new:,.0f}  |  오차율 중앙값: {median_pct_new:.3f}%  |  |diff%|>15%: {n_over15_new}건")


if __name__ == "__main__":
    main()
