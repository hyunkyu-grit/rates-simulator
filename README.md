# Rates Portfolio — KRW 금리 포트폴리오 관리 시스템

원화 이자율스왑(KRW IRS)·국고채 포트폴리오의 **프라이싱 → 리스크 → 손익 → 시나리오 시뮬레이션**을 한 화면에서 다루는 풀스택 프로젝트입니다.

| 구성 | 폴더 | 스택 | 역할 |
|---|---|---|---|
| **Backend** | [`IRS Pricer_Mock/`](IRS%20Pricer_Mock/README.md) | Python · FastAPI · numpy/scipy | 커브 부트스트래핑, NPV/KRD/PVBP, MtM, 일별 PnL, 시뮬레이션 API |
| **Frontend** | [`UIUX_test/`](UIUX_test/README.md) | Next.js 16 · React 19 · TypeScript | 대시보드, 포트폴리오 그리드, 시나리오 시뮬레이터, ES 백테스트 UI |
| Data | `Data/` (저장소 미포함) | Excel 워크북 | True Data.xlsx, BOK Base Rate.xlsx 등 시장데이터 |

## 주요 기능

- **프라이싱 엔진**: QuantLib 없이 numpy/scipy만으로 구현한 full-revaluation 엔진(`quant_engine.py`). 제로커브 부트스트래핑, 스케줄 생성, NPV·KRD·PVBP 산출. 변동금리 픽싱은 리셋일·서울 영업일 기준.
- **포트폴리오 대시보드**: KPI 카드, KTB/IRS 수익률곡선(전일 대비), Top Movers, 가상화 포지션 그리드와 Daily P&L.
- **손익 체계**: 모든 히스토리컬 PnL은 dirty MtM + 정산 현금(settled cash) 기준으로 통일 — MtM+Theta 항등식을 ₩1 이내로 검증하는 가드 테스트 포함.
- **시나리오 시뮬레이션**: 금리 경로 몬테카를로(σ 조절 가능) → 퍼센타일 팬차트(금리 경로 + 시나리오별 수익 이중축), 펀딩 비용(기준금리+10bp), 스왑 편입/제외와 TR 분해. Configure→Running→Results 단계 흐름.
- **Entry Signals 백테스트**: 오실레이터 기반 진입 신호의 백테스트 결과와 라이브 모니터링.
- **성능·안정성**: 커브 부트스트랩 메모이즈(`curve_cache`), TTL 캐시, 이벤트루프 보호(스레드풀), Fail-Fast 데이터 검증, 금리 소수단위 강제(422).

## 빠른 시작

```bash
# 1. 백엔드 — IRS Pricer_Mock/ 에서
python -m uvicorn irs_pricer.api.app:app --reload --port 8000
#    → API 문서: http://127.0.0.1:8000/docs

# 2. 프론트엔드 — UIUX_test/ 에서
pnpm install
pnpm dev
#    → http://localhost:3000
```

시장데이터 워크북(`Data/`)은 저장소에 포함되지 않습니다. 없어도 앱은 부팅되며, 앱의 업로드 페이지로 워크북을 올리면 폴더가 자동 생성됩니다. 자세한 내용은 [백엔드 README §0](IRS%20Pricer_Mock/README.md)을 참고하세요.

## 품질 게이트

```bash
# Backend (IRS Pricer_Mock/)
PYTHONPATH=$PWD python -m pytest tests/

# Frontend (UIUX_test/)
pnpm typecheck && pnpm lint && pnpm build && pnpm test
```

프론트에는 차트 색상 하드코딩·대비 위반을 잡는 vitest 게이트가 포함되어 있습니다.

## 꼭 알아야 할 규칙

1. **`quant_engine.py`는 수정 금지** — 원본(`rates-simulator-main/backend/quant_engine.py`)과 byte-identical 유지. 최적화는 외부 래퍼로만 (선례: `curve_cache.py`).
2. **금리는 소수(decimal) 단위** — `0.0305` = 3.05%. 퍼센트 스케일은 API가 422로 거부.
3. **차트 색상은 토큰 경유만** — `chart-colors.ts` / `--chart-*`. 손익 부호색은 Jade(+)/Berry(−).
4. **시뮬레이션 기준금리 2.75%는 수동 상수** — BOK 시계열에서 유도하지 말 것. 펀딩 = 기준금리 + 10bp.

## 문서 안내

- 개발 히스토리·의사결정 기록: `UIUX_test/SESSION*_REPORT.md`, `REPORT_s10~s18.md`
- 최신 통합 기준선: `UIUX_test/REPORT_integration_v4.md`
- 디자인 시스템: `UIUX_test/PRODUCT.md`, `UIUX_test/DESIGN.md`, `UIUX_test/WORK_ORDER.md`
- 시뮬레이터 마이그레이션 계획: `UIUX_test/MIGRATION_PLAN.md`
