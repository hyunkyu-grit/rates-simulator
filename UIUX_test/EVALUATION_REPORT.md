# krw-fi-pms — 시스템 평가 보고서

**평가일**: 2026-07-15 · **평가 세션**: 무인 실행, 읽기 전용 (본 파일 외 무수정)
**대상**: 프론트엔드 `UIUX_test` @ `feat/simulation-migration` `98eb8a2` + 백엔드 `IRS Pricer_Mock` @ `v2` `9b5de7f`
**렌즈**: ① UI/UX 테스터 (Marquee-grade 기준) ② 시니어 퀀트 개발자 — 두 렌즈 분리 유지

> **평가자 이해충돌 고지**: 이 세션의 이전 턴에서 평가자(assistant)가 일부 평가 대상 코드를 직접 작성했다
> (`lib/math/pvbp-sizing.ts`, N-leg 스프레드 모델, spread-position-panel, 크로스헤어 좌표 수정, 백엔드
> `DecimalRate` 가드/캐치올 미들웨어). 해당 영역의 점수·소견에는 저자 편향이 있을 수 있으므로 별도 표기했다.

---

## 1. Orientation (Phase 0)

### 1.1 리포지토리 상태

| | 프론트엔드 | 백엔드 |
|---|---|---|
| 브랜치 | `feat/simulation-migration` (origin에 push됨) | `v2` (origin에 push됨) |
| HEAD | `98eb8a2` perf(analytics): fingerprint request objects | `9b5de7f` perf(ttl-cache): TTL 60s→300s |
| worktree | 단일 (worktree 없음) | 단일 |
| 미커밋(in-flight) | `src/app/upload/page.tsx` (M) | `services/upload_service.py` (M) + `tests/test_upload_commit.py` (??) |

**in-flight = 스코프 제외**: 업로드 파일-잠금 재시도 수정이 양쪽에서 진행 중이다. 점수에는 반영하지 않되,
이 세션에서 **라이브로 관측된 업로드 장애**(§4 F-01)는 데스크 사용을 막는 사실이므로 보고한다.

**프롬프트 컨텍스트와 실제의 차이** (상상 코드 평가 금지 원칙에 따라 명시):
- "Backtest" 탭은 존재하지 않음 → 백테스트는 `entry-signals` 탭 내 패널(클라이언트 계산). 실제 탭:
  home / portfolio / **rates-history** / **entry-signals** / simulation / optimal / settings / upload.
- Recharts는 부재 — Simulation 차트는 lightweight-charts로 이관 완료(커밋 `9d79ff4`).
- 그 외 컨텍스트의 워크스트림은 전부 현 브랜치에 **존재 확인**: MtM+Theta 분해(`9d52a04`+`ac439e9`),
  blank-not-zero, PVBP 신용도순 정렬, RP 대시보드(KPI 리본+100% 스택바), 크로스헤어 수정, 3-leg
  spread, PVBP-중립 사이저.

### 1.2 스모크 체크 (이 세션 실측)

| 게이트 | 결과 |
|---|---|
| FE `tsc --noEmit` | ✅ clean |
| FE `next build` | ✅ "Compiled successfully in 4.3s", 13 라우트 정적 생성 |
| FE `vitest` | ✅ 81/81 (10 파일) |
| FE `eslint src` | ⚠️ **50 errors / 28 warnings** — 단, 36 errors는 미라우팅 고아 파일 5개에 집중(§4 F-08). 라이브 코드 에러 14 |
| BE `pytest` | ✅ **221 passed, 4 xfailed** (xfail 4 = 문서화된 data_source 이관 공백) |
| BE 앱 임포트/기동 | ✅ `/api/health` 200, 37 라우트, curve_cache installed |

### 1.3 실행 환경·도구

- 서버: FE dev :3000, BE uvicorn --reload :8000 — 둘 다 이 세션에서 백그라운드 기동(로그 파일 리다이렉트).
  기본 포트 점유자가 곧 본 시스템이므로 그대로 사용.
- **Playwright/스크린샷 도구 부재** (package.json 확인) → 픽셀 단위 판단은 전부
  **needs manual verification**으로 분류(§6). 본 평가의 UI 판단은 SSR 응답·컴포넌트 코드·계산된
  대비율·라이브 API 응답에 근거한다.

---

## 2. 스코어카드

### 2.1 UI/UX (Marquee 기준, 1–5)

| 항목 | 점수 | 증거 |
|---|---|---|
| Information density & glanceability | **4** | 한 줄 데이터 리본(portfolio-overview.tsx:152-157: 평가금액·액면금액·평균YTM·헷지듀레이션), `tabular-nums` 전면 적용(positions-grid defaultColDef cellStyle, KrwCell), **big-figure 컴포넌트 실존**: price-display.tsx가 DESIGN.md 규격 그대로 3분할 렌더(dim base "3.4" / bold 3자리 "567" / dim unit "%") — grid RATE열·entry-signals에서 사용. 감점: 컴팩트 단위 이원화(F-07) |
| Visual hierarchy | **4** | Total만 emphasis(weight 600), 구성요소는 400 — "위계는 weight로, hue는 방향"이 코드 주석으로 명문화(book-daily-pnl-table.tsx:64-68). 부분합은 emphasis를 **박탈**당하고 ‡로 강등(:237-246). 픽셀 확인은 미실시 |
| Consistency (tokens) | **3** | 토큰 규율은 신규 코드에서 강함(simulation slice는 ESLint로 hex 금지 강제). 감점 근거: 라이브 코드 hex 리터럴 32건/14파일(대부분 canvas 제약으로 불가피하나 전부는 아님), Daily P&L 테이블 "B/M" vs lib/format.ts "조/억" 단위 공존(F-07), pnl-trace PAY/REC의 semantic-fill이 DESIGN.md:187 위반(기존 코드), 고아 5파일은 무효 토큰 사용 |
| System status & feedback | **5** | 이 시스템의 백미. 소스별 신선도 리본(QuoteSourceRibbon: 소스명+최신일+⌛툴팁), 모든 패널이 가격 기준일을 명시(portfolio-overview.tsx:132-135 "close ·" — Daily P&L은 T 표시), 로딩 스켈레톤/스피너/에러 상태 분리, 부분합 ‡ 각주가 어느 소스가 왜 늦는지까지 문장으로 설명(:262-264) |
| Empty & missing-data states | **5** | blank-not-zero가 계약 수준으로 관철: BE `mtm: float \| None` + `mtm_complete`(service:585-598) → API 봉투 → api-types.ts 문서화된 필드 → UnknownCell "—"(+왜 모르는지 툴팁). PVBP 표의 빈 버킷과 동일한 — 처리로 통일(주석 명시). 백엔드 테스트가 고정(test: premarket/mtm_complete 5건+) |
| Interaction cost | **3** | 최대 PVBP: Portfolio grid DV01 헤더 정렬 2클릭. 최악 퍼포머: 북 단위는 한눈(3북+Total), **포지션 단위 드릴다운 부재**(F-16). 스프레드 작성: 드롭다운 3×leg — 무겁지만 가드 있음. **키보드 레이어 전무**: 팔레트/단축키 없음(grep: sidebar.tsx의 keydown 1건뿐)(F-11). 업로드 게이트는 1회성(persist) |
| Dark theme legibility | **3** | **계산된 WCAG 대비**: fg-primary 13.5:1 ✅, fg-secondary 9.3:1 ✅, fg-muted 5.0:1(surface)✅/4.3:1(base)⚠️, **fg-dim 2.8:1/2.4:1 — AA(4.5)와 AA-Large(3.0) 모두 미달**. 문제는 fg-dim이 하필 load-bearing 텍스트에 쓰인다는 것: ‡부분합 각주, "과거시점=재평가" 경고문(F-03) |
| Charting UX | **4** | 커스텀 레티클+시리즈 스냅(이축에서 각자 축으로 해석), 좌축 오프셋 버그는 금일 수정+회귀테스트 7건(snap-reticle.test.ts) — *평가자 저자 편향 주의*. entry-signals 3패널 시간축 동기화+날짜 가이드. 풍부한 툴팁(pnl-trace 4행). Simulation 차트는 의도된 최소구현(툴팁 등 S5-후속 명시). 픽셀 정렬은 미검증 |

**UX 평균 3.9** — 상태·정직성 계열은 Marquee급, 물리적 가독성(대비)과 키보드가 발목.

### 2.2 Senior Quant Developer (1–5)

**B1. 아키텍처**

| 항목 | 점수 | 증거 |
|---|---|---|
| Separation of concerns | **4** | 4층 분리 견고(pure engine ← loaders ← services ← api; README `43896a9`로 최신화). React 컴포넌트 안에 금융수학 없음 — 단, **RV leg PVBP 근사가 FE lib에 존재**(pvbp-sizing.ts, 사유 문서화됨, F-10) + 채권 정적 파라미터의 source of truth가 브라우저 blotter-parser(설계상 선택, 문서화됨) |
| Contract design | **3** | 분석 라우트가 `-> dict`/`list[dict]` — **response_model 부재**(portfolio_analytics.py:100), TS 타입은 수작업 미러(api-types.ts — 주석 품질은 높음: mtm_complete 의미까지 이식). 코드젠 없음 → 드리프트는 규율+테스트에만 의존(F-09). 이번 세션 드리프트 발견: 0건 |
| Extensibility | **4** | 4번째 북: FE `lib/constants.ts:45` BOOKS 1곳 + 데이터(BE는 데이터 파생이라 무수정). 새 섹터: `_SECTOR_ORDER` 1곳 — **미등록 섹터도 안 죽고** 회사채~IRS 사이 배치+경고 로그(service:53-59). 새 테너: `_TENOR_COLUMNS`+engine KRD_TENORS+loaders 3곳(문서화 안 된 3중 목록). 새 상품군: services/engine 신설 필요(중간 난도) |
| State management | **5** | 측정 기반 최적화의 모범: 요청 지문을 렌더당 1회 계산해 queryKey에 사용(`98eb8a2`, use-portfolio-analytics.ts:104-144 — funding_spread 변경 시 refetch까지 지문에 포함), BE ttl_cache는 content-addressed 키+astuple(필드 추가 자동 반영, service:106-141)+문서화된 invalidation 계약, DB-불가용 latch(`cb06cd9`). 이번 세션 실측: cold 11.6s → warm 캐시 hit |

**B2. 수치 엔지니어링 규율**

| 항목 | 점수 | 증거 |
|---|---|---|
| 반올림 위치 | **5** | 표시층에서만. allocation service는 "**의도적 미반올림** — 100% 스택 세그먼트를 4dp 반올림하면 합이 99.9999"라고 주석으로 선언(:265-268). formatPnlKrw/format.ts 전부 display-only. 표시 반올림의 계산 재유입: 읽은 경로에서 **발견 0건** |
| 명시적 허용오차 | **4** | 선언된 것: brentq xtol=1e-12(engine), Σw 판정 1e-9(pvbp-sizing.ts), UI 잔차 표시 임계 \|net\|<1 KRW(spread-position-panel), 클릭 반경 24px(상수+주석). KRD↔parallel 불일치는 숨기지 않고 "품질 신호로 노출"(risk.py:64-74). 감점: FE 일부 비교(예: total_eval_amt>0)는 관행적 |
| 부호 규약 | **3** | IRS: receive-fixed=+ 를 service가 주석으로 선언(:667-669), FE 사이징 P&L=−pvbp·Δy 동일 규약. **발견: 채권 PVBP가 두 규약으로 공존** — blotter `p.pvbp`는 롱=+(­_bond_pnl:484, top3:696이 그렇게 소비) vs allocation `_revalue`는 "롱이면 음수"로 정의(문서화, :130-135) 후 abs()로 중화(:225-227). 오늘은 무해하나 이름이 같아 위험(F-04) |
| 집계의 float 처리 | **4** | 순차 float 합(파이썬/JS) — 이 규모(686 포지션)에서 적정. None 제외 집계는 명시적(known 리스트 분리, service:585-588). 100% 스택 share는 미반올림 원값 전송 |

**B3. 금융 방법론** — 종합 **4**

- **PnL 분해 = 이 코드베이스에서 가장 잘 설계된 부분.** theta: "호가를 종가에 고정, 평가일만 롤"
  — 정의 자체가 코드(±roll_quotes_to:258-270)이며, **par 고정=캐리+롤다운 포착이고 '할인커브 절대고정
  (캐리만)'과 다르다는 대안 관행까지 주석에 명기** → tier(ii) 문서화의 모범. mtm: 동일 날짜 T에서
  호가만 교체. **망원급수로 잔차 버킷이 구조적으로 불가능**(:322-339), (close,T] 실현현금 보정으로
  쿠폰일 세타 급락 아티팩트 제거(`ac439e9`, _realized_swap_cash + 채권 동등 보정 :448-457).
  순서 의존성: 순차 범프가 아니므로 해당 없음. 재조정: `test_total_equals_mtm_plus_theta_exactly` 포함
  스위트 221 통과로 고정.
- **MtM 데이터 정책 = 스펙 초과 달성.** 소스별 as_of 판정(IRS 스냅샷 유무 vs Credit Matrix **정확
  일치** — "≤as_of 최신값" 폴백이 0처럼 보이는 것까지 차단, :538-544), None이 집계·API·UI까지 관통,
  부분합은 `mtm_complete=False`로 자기 고발.
- **PVBP 정의**: +1bp **단측 상향**, **par 노드** 범프, 재부트스트랩(risk.py:55-61 문서화). 어디서나
  동일 소비. 대칭 범프 아님 → tier(ii) 문서화된 선택. 채권은 시장수익률 +1bp 단측(allocation:172).
- **PVBP-중립 사이징** (*평가자 저자*): nᵢ = c·wᵢ/pᵢ, net = c·Σwᵢ — Σw=0일 때만 중립이라는 조건과
  "명목 비율 고정은 해가 0뿐"이라는 불가능성을 **UI 툴팁에 한국어로 명시**. 실측 예제(fly +1/−2/+1,
  국고 3/5/10Y @3.0/3.5/4.0%, 앵커 3Y=100억): 명목 100/−125.3/34.9억, PVBP 2.83M/−5.66M/2.83M
  KRW/bp(=1:−2:1), net=0.00e0 — 23개 단위테스트로 고정. 범프 단위 일관성: 양 leg 모두 소수 수익률
  +1bp 동일. *단* leg PVBP가 FE 폐형 근사(F-10).
- **KPI 정의**: 평균 YTM=평가금액가중 mtm_yield(코드 선언:662-664), 헷지 듀레이션=(채권 PVBP+IRS
  delta)×10⁴/평가금액(:666-671) — **코드에는 선언, UI에는 미표기**(F-05). 차트 기준은 UI 표기
  ("PVBP 기준"/"평가금액 기준" — portfolio-overview.tsx:164,171).
- **분류 완전성**: 만기 3버킷 경계 명시적(<1 / [1,3) / ≥3, allocation:48-53), 전역 커버(총함수).
  섹터: 미지 섹터 무손실 처리+경고(PVBP표), allocation은 커브 없는 종목만 제외하되 **제외 수를
  응답에 공개**(unpriceablePositions, 컬럼별 positionCount) — share 100%가 은폐가 아니라 공시와
  동행. UI는 재평가 경고문은 띄우나 unpriceable 수는 미표기(F-15).
- **달력**: naive date + `next_kr_business_day`(KR 휴일 캘린더 단일 소스, core/errors도 동일 소스
  명시) — KST 단일 데스크 가정, tz 처리 없음(tier-ii, 현 용도 적정).

**B4. 엔지니어링 품질** — **3**

- 수학 경로 테스트: BE 221(분해·재조정·mtm_complete·업로드 계약·리포지토리), FE 81 중 순수 로직
  7파일(pvbp-sizing 23, rv-instruments 10, scenario-curves, snap-reticle, 지문, persist 마이그레이션,
  시간축) + jsdom 렌더 2 + MSW 계약 1 — **수학이 UI보다 두텁게 덮임** ✅.
- 감점: `any` 34건(고아 제외 시 ~10: api-client 5, pnl-trace 4), **고아 데드코드 5파일이 lint 에러의
  72% 점유**(F-08), formatKrw류 중복은 금일 일부 정리됐으나 B/M 사본 1건 잔존(F-07), Daily P&L
  Total 집계 중복 계산(:604-606, F-13).

---

## 3. 워크플로 워크스루 (A1) — 코드·API 근거, 픽셀 미검증

**시나리오 1 — 개장 전 모닝 체크** ✅ (스펙 충족 확인)
백엔드가 소스별로 as_of 유무를 판정해 응답에 싣고(quote_sources), 화면은 (a) 헤더에 as_of 날짜,
(b) 소스별 리본 "IRS 2026-07-06 ⌛ · Credit Matrix 2026-07-13" 식 표기+툴팁, (c) MtM 셀 "—"+
"unknown, not zero" 툴팁, (d) Total ‡+보통 굵기 강등, (e) 하단 각주가 어떤 소스가 빠졌는지 명시.
**"세타뿐"이라는 단순 문구를 일부러 쓰지 않은 점**(한 소스만 열린 반개장도 정확히 표현, 주석
:257-260)이 인상적. 플랫 포지션 오독 가능성: 구조적으로 차단됨. *잔여 리스크*: — 와 ‡가 fg-dim
계열이라 대비 미달(F-03) — 정직성이 물리적으로 안 보일 수 있음.

**시나리오 2 — 포트폴리오 스캔** ⚠️ 마찰
최대 PVBP: Portfolio 탭→DV01 헤더 클릭(2클릭, ag-grid 정렬) — 양호. 최악 데일리 퍼포머:
북 단위는 Daily P&L 표에서 한눈에 되지만(3북+Total) **포지션 단위 드릴다운이 없다** — 어떤 채권이
오늘 깨졌는지는 이 화면으로 답 불가(F-16). Marquee라면 행 확장→포지션 분해가 기본.

**시나리오 3 — 스프레드/버터플라이** ✅ (오늘 커밋 기준; *저자 편향*)
2-leg 기본/3-leg(fly) 세그먼트 토글, leg별 부호 가중치(기본 +1/−1, +1/−2/+1), Σw≠0이면 "PVBP
중립 불가(net∝Σw)" 경고가 **작성 시점에** 노출 — 사이징 단계가 아니라 정의 단계에서 오용 차단.
가중치 입력은 문자열 보관+Add 시 파싱으로 음수/소수 타이핑 가능(금일 수정분). 발견 가능성:
Rates History 셀렉터 내 위치라 신규 사용자 탐색 필요 — 중간.

**시나리오 4 — PnL Trace 전략 테스트** ✅ (*저자 편향*)
스프레드 선 클릭(24px 반경)→Position 패널. MANUAL: leg별 억 단위 입력, net PVBP 잔차 실시간.
PVBP-NEUTRAL: 앵커 leg+금액만 입력→나머지 자동, **패널이 공식(nᵢ=c·wᵢ/pᵢ)과 "가중치는 PVBP
기준으로 부과됨, 명목 비율 고정은 불가능"을 문장으로 설명**, 잔차 행은 \|net\|<1 KRW에서 양성
색상. "자동 사이징이 무엇을 왜 했는지"는 스펙 요구 이상으로 답함. 진입일 P&L 경로는 평행이동
상쇄가 테스트로 고정.

**시나리오 5 — 크로스탭 세션** ⚠️ 1건 중대
Home↔Rates History↔Entry Signals: 토큰·dockview·— 처리·기준일 표기 일관(코드 대조 기준).
Simulation: 시각 언어는 이식 완료(슬라이스 lint가 hex 금지 강제)이나 **Run이 죽어 있다** —
`POST /api/simulate` → **404 실측**(현 백엔드 37 라우트에 simulate 없음; 별도 시뮬레이터 백엔드
미기동). config 패널은 작동, 실행 시 에러 상태로 종료(F-02). Optimal 탭: dockview 셸 확인,
계산 실체는 이번 세션 미심층 — **needs deeper review**로 분류.

---

## 4. Findings

| ID | Lens | Tier | Sev | 증거 | 방향 |
|---|---|---|---|---|---|
| F-01 | Quant | defect | **High** | 업로드 커밋이 파일 잠금에 전패: 이 세션 backend.log에 `PermissionError WinError 5` @ upload_service._commit `os.replace(tmp → True Data.xlsx)` **6×500**; 잠금은 간헐(직후 재현 시 200, 14.8s, 686포지션). 인포맥스 터미널(실행 중 확인) 유력 | in-flight 수정(재시도+FileInUseError 한국어 메시지+test_upload_commit.py)을 커밋·검증 — 데스크 사용 전 필수 |
| F-02 | UX | defect | **High** | Simulation Run 불능: `POST :3000/api/simulate` → 404 실측. 탭 UI는 정상 렌더 | 시뮬레이터 백엔드를 별도 오리진으로 기동(`NEXT_PUBLIC_SIMULATION_API_BASE_URL`) 또는 라우트 이식; 그때까지 Run에 "백엔드 미연결" 상태 표기 |
| F-03 | UX | defect(a11y) | Med | fg-dim 대비 2.81:1(surface)/2.38:1(base) — AA·AA-Large 미달 **계산치**. ‡각주(book-daily-pnl-table:261)·재평가 경고문(portfolio-overview:177)이 이 톤 | --fg-dim 밝기 1스텝 상향 또는 load-bearing 문구만 fg-muted로 승급 |
| F-04 | Quant | undocumented assumption | Med | 채권 PVBP 부호 이중 규약: blotter p.pvbp 롱=+(소비처 3곳) vs allocation `_revalue` 롱=−(문서화) 후 abs() 중화 | "KRW per +1bp, signed" 하나로 규약 문서화, 나머지는 어댑터 명시 |
| F-05 | Quant | undocumented assumption | Low | 평균 YTM(평가금액가중)·헷지 듀레이션(net PVBP×10⁴/평가금액, IRS 포함) 정의가 코드에만 존재 | KPI 라벨 툴팁으로 가중·산식 공개 |
| F-06 | Quant | undocumented assumption | Low | PVBP/KRD = 단측 +1bp **par** 시프트(재부트스트랩) — 코드 문서화됨, 대칭 아님 | README/툴팁에 범프 규약 1줄; 필요시 대칭 옵션 |
| F-07 | UX | polish | Med | KRW 컴팩트 단위 이원화: Daily P&L 로컬 B/M(:31-36) vs lib/format.ts 조/억(리본 사용) — 같은 탭 두 수량 체계 | 조/억으로 통일, 로컬 사본 제거 |
| F-08 | Quant | polish | Med | 고아 5파일(scenario-simulator/preview·pricer-page·trade-entry·impact-grid): lint 에러 36/50, 무효 토큰, @ts-nocheck — S7 이후 미라우팅 | 삭제 (별도 커밋) |
| F-09 | Quant | risk | Med | 분석 라우트 무 response_model + 수작업 TS 미러, 코드젠 없음 | Pydantic response_model 도입→OpenAPI→TS 생성 |
| F-10 | Quant | undocumented assumption | Low | RV leg PVBP가 FE 폐형 근사 D=(1−(1+y)^−T)/y — 북 포지션(엔진 재부트스트랩)과 이원 산출. 코드·UI에 근사임을 명시함 (*저자*) | 후속: RV leg도 백엔드 PVBP 옵션 |
| F-11 | UX | polish | Low | 키보드 레이어 부재(팔레트·단축키 없음 — grep 근거) | cmd-K 팔레트+그리드 단축키 (Marquee 갭) |
| F-12 | UX | undocumented assumption | Low | Theta 규약(par 고정 롤 = 캐리+롤다운)이 UI 헤더에 미표기 | Theta 컬럼 헤더 툴팁 |
| F-13 | Quant | polish | Low | Total 집계 2회 계산 + by_book 내 Total 행과 daily_pnl 중복(service:604-618) | 1회 계산 재사용 |
| F-14 | UX | needs manual verification | — | big-figure 픽셀 렌더, ‡ 가독성, 좌축 차트 크로스헤어 정렬(단위테스트만 존재), 스택바 호버 — 도구 부재로 미검증 | Playwright 도입 후 시각 회귀 |
| F-15 | Quant | undocumented assumption | Low | allocation share가 가격산정 가능 부분집합 기준 100% — API는 공시(unpriceable/positionCount)하나 UI 미표기 | unpriceable>0이면 경고문에 수치 병기 |
| F-16 | UX | friction | Med | 포지션 단위 일간 P&L 드릴다운 부재 — 최악 퍼포머 추적이 북 레벨에서 끊김 | 북 행 확장→포지션 분해 뷰 |
| F-17 | Ops | observed risk | Med | uvicorn --reload가 서비스 파일 저장 중간 상태를 리로드하다 프로세스 사망(이 세션 실측, 수동 재기동) | 데스크 기동은 --reload 제거+supervisor |

---

## 5. Top 5 강점 / Top 5 리스크

**강점**
1. **잔차 없는 P&L 분해** — 망원급수+실현현금 보정, 대안 관행까지 문서화, 항등식이 테스트로 고정 (Quant)
2. **모름≠0의 계약화** — None이 엔진→API→화면까지 관통, 부분합 자기 고발(‡·mtm_complete), 소스별 신선도 (양 렌즈, Marquee 도달점)
3. **측정 기반 성능 규율** — 지문 queryKey, content-addressed TTL 캐시+invalidation 계약, 178×→1 커브 중복 제거 이력 (Quant)
4. **오용 차단형 입력 가드** — DecimalRate 422(퍼센트 오타의 조용한 붕괴 차단), Σw≠0 사전 경고, 사이징 공식 UI 공개 (*일부 저자*)
5. **정직한 재평가 공시** — "과거 컬럼은 보유 이력이 아니라 현재 북의 재평가"라는 load-bearing 경고문과 분모 공시 (UX)

**리스크**
1. **F-01 업로드 잠금** — 유일한 데이터 반입로가 간헐 전패 (데스크 차단급)
2. **F-02 Simulation 데드 Run** — 탭 하나가 통째로 비기능
3. **F-09 수작업 계약** — 팀 확장 시 드리프트는 시간 문제
4. **F-03 dim 대비** — 정직성 장치가 물리적으로 안 읽힐 수 있음
5. **F-04 PVBP 부호 이중 규약** — 지금은 abs()가 지켜주지만 이름이 같다

---

## 6. 우선순위 권고

**P0 — 데스크 사용 전**
- F-01 업로드 잠금 수정 랜딩+검증 (S; in-flight)
- F-02 시뮬레이터 백엔드 연결 또는 Run 비활성+사유 표기 (S–M)
- F-17 운영 기동 스크립트: --reload 제거 (S)

**P1 — 다음 스프린트**
- F-03 dim 대비 승급 (S) · F-16 포지션 드릴다운 (M) · F-09 response_model+코드젠 (M)
- F-08 고아 삭제 (S) · F-07 단위 통일 (S) · F-04 PVBP 부호 규약 단일 문서화 (S)

**P2 — 폴리시**
- F-11 키보드 팔레트 (M) · F-05/F-06/F-12/F-15 정의 툴팁 일괄 (S) · F-14 Playwright 시각 회귀 (M) · F-13 (S)

---

## 7. 종합 판정

**오늘 기준 무감독 데스크 배포: 불가. 감독 하 내부 베타(Home·Portfolio·Rates History·Entry
Signals 코어): 가능** — 단 F-01이 랜딩된 직후부터.

근거: 코어 대시보드의 방법론(분해·MtM 정책·PVBP 일관성)은 검증 가능한 수준으로 견고하고 테스트로
고정되어 있으며(BE 221/FE 81 green, 빌드·타입 clean), 상태·결측 공시는 상용 데스크 도구 기준으로도
드문 완성도다. 반면 (i) 데이터 반입로가 간헐 전패하고(F-01, 수정 in-flight), (ii) 5개 탭 중 1개의
핵심 동작이 404이며(F-02), (iii) 시각 검증 인프라가 0이라 픽셀 레벨은 전부 미확인이다(F-14).

**최단 경로 (합산 ~1주 내외)**: F-01 랜딩·검증 → 시뮬레이터 오리진 연결 또는 Run 게이팅 →
--reload 제거 기동 → dim 대비 1스텝 → 고아 삭제. 이후 감독 베타로 실사용 피드백을 받으면서
P1(코드젠·드릴다운)을 진행하는 것이 현실적이다.

---

## 8. Open Questions & 가정 (무인 실행 중 미중단 원칙에 따라 기록)

1. **"krw-fi-pms" 매핑**: 리포 명명이 로컬에 없어 FE `UIUX_test`+BE `IRS Pricer_Mock` 조합으로
   해석, 보고서는 FE 루트에 배치. (두 리포가 한 시스템임은 API 소비 관계로 확인)
2. **평가 기준 트리**: "현 브랜치"를 *체크아웃된 워킹트리(=실제 구동 코드)*로 해석 — HEAD와의
   차이는 업로드 관련 2파일뿐이며 in-flight로 명시 제외.
3. **Optimal 탭 심층**: 셸 구조만 확인, 계산 실체 미평가 — 심층 리뷰 필요로 기록.
4. **포트**: 3000/8000 점유자가 본 시스템이라 재사용(프롬프트의 '다른 포트' 조항은 비적용 판단).
5. **프롬프트 컨텍스트 드리프트**: "Backtest 탭"·"Recharts"는 현 코드에 부재(§1.1) — 상상 평가
   대신 실체 기준으로 평가.
6. **저자 편향**: §서두 고지 참조 — 해당 영역(F-10 포함) 점수는 제3자 재검 권장.

*모든 수치·판정은 이 세션에서 실행·계산·조회한 결과에 근거함. 픽셀 판단은 전부 F-14로 유보.*
