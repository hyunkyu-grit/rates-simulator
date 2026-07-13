'use client';

import React, { useState } from 'react';
import * as XLSX from 'xlsx';
import { differenceInDays } from 'date-fns';

interface ExcelUploaderProps {
  onDataLoaded: (data: any[]) => void;
  onParRatesLoaded?: (parRates: { t: number; rate: number; maturityDate?: string; tenor?: string }[]) => void;
  baseDate?: string;
}

// 엑셀 날짜 안전 파싱 함수
const parseExcelDate = (excelDate: any) => {
  if (!excelDate) return new Date();
  if (typeof excelDate === 'number') {
    return new Date(Math.round((excelDate - 25569) * 86400 * 1000));
  }
  return new Date(excelDate);
};

// 종목명("SEQ/CCY/YYMMDD-YYMMDD/RATE/TYPE")에서 진짜 최초 시작일을 파싱.
// 파일의 '시작일' 컬럼은 롤링 종목(이미 리셋을 거친 종목)의 경우 원래 거래
// 시작일이 아니라 '현재 이자구간의 시작일'(사내 시스템이 매 분기 갱신하는
// 롤링값)을 담고 있을 수 있다 — 예: 시작일 컬럼이 2026-03-23이지만 종목명은
// 251222-271222(진짜 최초 시작일 2025-12-22). ISDA Forward Generation은
// "항상 원래 앵커에서 n개월"로 지급일을 계산하므로, 롤링된 날짜를 앵커로
// 잘못 넣으면 그 뒤 지급일이 하루 정도씩 밀린다(백엔드에서 실측 확인).
// 종목명의 날짜가 더 신뢰할 수 있는 앵커라 이를 우선 사용한다.
const parseNameStartDate = (name: string): string | null => {
  const m = String(name || '').match(/(\d{6})-(\d{6})/);
  if (!m) return null;
  const s = m[1];
  const yy = parseInt(s.slice(0, 2), 10);
  const mm = parseInt(s.slice(2, 4), 10);
  const dd = parseInt(s.slice(4, 6), 10);
  if (mm < 1 || mm > 12 || dd < 1 || dd > 31) return null;
  return `${2000 + yy}-${String(mm).padStart(2, '0')}-${String(dd).padStart(2, '0')}`;
};

// KRD 기둥 (4Y, 7Y 포함)
const pillars = [
  { name: '1D', y: 1/365 }, { name: '3M', y: 0.25 }, { name: '6M', y: 0.5 }, { name: '9M', y: 0.75 },
  { name: '1Y', y: 1 }, { name: '1.5Y', y: 1.5 }, { name: '2Y', y: 2 },
  { name: '3Y', y: 3 }, { name: '4Y', y: 4 }, { name: '5Y', y: 5 },
  { name: '7Y', y: 7 }, { name: '10Y', y: 10 }
];

export default function ExcelUploader({ onDataLoaded, onParRatesLoaded, baseDate = '2026-03-24' }: ExcelUploaderProps) {
  // [추가] 엑셀 파싱 중임을 나타내는 로딩 상태
  const [isUploading, setIsUploading] = useState(false);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    // 로딩 UI 켜기
    setIsUploading(true);

    // [핵심 해결책] 브라우저가 화면(로딩 스피너)을 먼저 그릴 수 있도록 50ms 숨통을 틔워줌 (메인 스레드 블로킹 방지)
    setTimeout(() => {
      const reader = new FileReader();
      
      reader.onload = (evt) => {
        try {
          console.log("1. 엑셀 파일 파싱 시작...");
          const bstr = evt.target?.result;
          const wb = XLSX.read(bstr, { type: 'binary' });

          // 변동표 파싱
          const bondShockSheet = wb.SheetNames.find(n => n.includes('채권 변동표'));
          const swapShockSheet = wb.SheetNames.find(n => n.includes('스왑 변동표'));

          // 테너(문자열)를 연 단위(숫자)로 변환하는 헬퍼 함수
          const parseTenorToYears = (tenor: string) => {
            const t = String(tenor).toUpperCase().replace('년', 'Y').replace('개월', 'M').replace('일', 'D').trim();
            if (t.includes('Y')) return parseFloat(t) || 0;
            if (t.includes('M')) return (parseFloat(t) || 0) / 12;
            if (t.includes('D')) return (parseFloat(t) || 0) / 365;
            return parseFloat(t) || 0;
          };

          // [채권 전용 다중 섹터 커브 파서]
          const buildBondShockCurves = (sheetName: string | undefined) => {
            if (!sheetName) return {};
            const data = XLSX.utils.sheet_to_json(wb.Sheets[sheetName]);
            const curves: { [key: string]: { t: number, val: number }[] } = {};
            
            if (data.length === 0) return curves;
            const keys = Object.keys(data[0] as any);
            const tenorKey = keys.find(k => String(k).includes('연물') || String(k).includes('테너')) || keys[0];

            // '테너', '금리' 열을 제외한 모든 열을 크레딧 섹터로 인식하여 배열 초기화
            keys.forEach(k => {
              if (k !== tenorKey && !String(k).includes('금리') && !String(k).includes('Mid')) {
                curves[k] = [];
              }
            });

            // 데이터 채우기
            data.forEach((row: any) => {
              const t = parseTenorToYears(String(row[tenorKey] || ''));
              if (t <= 0) return;
              Object.keys(curves).forEach(sectorKey => {
                const val = Number(row[sectorKey]);
                if (!isNaN(val)) curves[sectorKey].push({ t, val });
              });
            });

            // 각 커브 t 기준으로 정렬
            Object.keys(curves).forEach(k => curves[k].sort((a, b) => a.t - b.t));
            return curves;
          };

          // 스왑용 단일 커브 파서 (기존 로직 유지)
          const buildShockCurve = (sheetName: string | undefined, type: 'bond' | 'swap') => {
            if (!sheetName) return [];
            const data = XLSX.utils.sheet_to_json(wb.Sheets[sheetName]); 
            const curve: { t: number, val: number }[] = [];
            
            data.forEach((row: any) => {
              const keys = Object.keys(row);
              if (keys.length === 0) return;
              
              const tenorKey = keys.find(k => String(k).includes('연물') || String(k).includes('테너')) || keys[0];
              let t_str = String(row[tenorKey] || '');
              let val = 0;
              
              if (type === 'swap') {
                const shockKey = keys.find(k => String(k).includes('전일비') || String(k).includes('bp'));
                if (!shockKey) return;
                val = Number(row[shockKey]) || 0;
              } else {
                const shockKey = keys.find(k => String(k).includes('국채'));
                if (!shockKey) return;
                val = Number(row[shockKey]) || 0;
              }
              
              const t = parseTenorToYears(t_str);
              if (t > 0 && !isNaN(val)) curve.push({ t, val });
            });
            return curve.sort((a, b) => a.t - b.t);
          };

          const bondShockCurves = buildBondShockCurves(bondShockSheet); 
          const swapShockCurve = buildShockCurve(swapShockSheet, 'swap'); 

          // 특정 시점(t)의 변동폭(bp)을 선형 보간하는 함수
          const getInterpolatedShock = (targetYears: number, curve: { t: number, val: number }[]) => {
            if (curve.length === 0) return 0;
            if (targetYears <= curve[0].t) return curve[0].val;
            if (targetYears >= curve[curve.length - 1].t) return curve[curve.length - 1].val;
            
            for (let i = 0; i < curve.length - 1; i++) {
              if (targetYears >= curve[i].t && targetYears <= curve[i+1].t) {
                const range = curve[i+1].t - curve[i].t;
                const weight = (targetYears - curve[i].t) / range;
                return curve[i].val * (1 - weight) + curve[i+1].val * weight;
              }
            }
            return 0;
          };

          // 1. 현물 채권 파싱
          const bondSheetName = wb.SheetNames.find(n => n.includes('채권')) || wb.SheetNames[0];
          const bondSheet = wb.Sheets[bondSheetName];
          const bondData = XLSX.utils.sheet_to_json(bondSheet);

          const parsedBonds = bondData.map((row: any, index: number) => {
            const remainingDays = Math.round(Number(row['잔존일수']) || 0);
            const years = remainingDays / 365;

            const rawPvbp = Number(row['Duration가중 평가액']) || 0;
            const pvbp = rawPvbp / 10000; 

            const subClass = String(row['상품소분류명'] || '').trim();
            let mappedSector = '기타';

            switch (subClass) {
              case '국고채': mappedSector = '국고채'; break;
              case '통안채': mappedSector = '통안채'; break;
              case '특수은행채': mappedSector = '특은채'; break;
              case '일반은행채': mappedSector = '시은채'; break;
              case '공사공단채':
              case '비금융특수채':
              case '지방공사특수채': mappedSector = '공사채'; break;
              case '금융회사채': mappedSector = '여전채'; break;
              case '일반사채': mappedSector = '회사채'; break;
              default: mappedSector = '기타';
            }

            let tenor = '30Y';
            if (years <= 0.25) tenor = '3M';
            else if (years <= 0.5) tenor = '6M';
            else if (years <= 0.75) tenor = '9M';
            else if (years <= 1) tenor = '1Y';
            else if (years <= 1.5) tenor = '1.5Y';
            else if (years <= 2) tenor = '2Y';
            else if (years <= 3) tenor = '3Y';
            else if (years <= 4) tenor = '4Y';
            else if (years <= 5) tenor = '5Y';
            else if (years <= 7) tenor = '7Y';
            else if (years <= 10) tenor = '10Y';

            const krdMap: { [key: string]: number } = {};
            krdMap[tenor] = pvbp;

            const bondMaturityDate = new Date(new Date(baseDate).getTime() + remainingDays * 86400000);
            const bondMaturityStr = `${bondMaturityDate.getFullYear()}-${String(bondMaturityDate.getMonth()+1).padStart(2,'0')}-${String(bondMaturityDate.getDate()).padStart(2,'0')}`;

            let curveKey = '국채';
            if (mappedSector.includes('국고') || mappedSector.includes('통안')) curveKey = '국채';
            else if (mappedSector.includes('시은')) curveKey = '은행채';
            else if (mappedSector.includes('특은') || mappedSector.includes('공사')) curveKey = bondShockCurves['특은채'] ? '특은채' : '은행채';
            else if (mappedSector.includes('여전')) curveKey = '카드채';
            else if (mappedSector.includes('회사')) curveKey = '회사채';

            const targetCurve = bondShockCurves[curveKey] || bondShockCurves['국채'] || [];

            let expectedDeltaPnL = 0;
            Object.entries(krdMap).forEach(([tenor, pvbp]) => {
              const t_years = parseTenorToYears(tenor);
              const shockBp = getInterpolatedShock(t_years, targetCurve);
              expectedDeltaPnL += pvbp * (-shockBp); 
            });

            return {
              id: `bond-${index}`,
              name: String(row['종목명'] || ''),
              book: String(row['펀드명'] || 'RP Fund'),
              bondType: 'cash',
              sector: mappedSector,
              notional: (Number(row['결제장부수량(만)']) || 0) * 10000,
              evaluationAmount: Number(row['평가금액']) || 0,
              remainingDays,
              tenor,
              pvbp,
              entryYield: Number(row['매수수익율']) || 0,
              mtmYield: Number(row['민평수익율']) || 0,
              expectedDeltaPnL,
              duration: Number(row['듀레이션']) || 0,
              krdMap
            };
          });

          // 2. IRS Par Rate 시트 파싱
          let irsParRates: { t: number; rate: number; maturityDate?: string; tenor?: string }[] = [];
          const parRateSheetName = wb.SheetNames.find(
            n => n.toLowerCase().includes('par rate') || n.toLowerCase().includes('zero curve')
          );
          if (parRateSheetName) {
            const prData = XLSX.utils.sheet_to_json(wb.Sheets[parRateSheetName]);
            irsParRates = (prData as any[]).map((row: any) => {
              const keys = Object.keys(row);
              const tenorKey = keys.find(k => String(k).includes('테너') || String(k).includes('연물')) || keys[0];
              const rateKey  = keys.find(k => String(k).includes('당일') || String(k).includes('mid') || String(k).includes('금리') || String(k).toLowerCase().includes('rate'));
              const matKey   = keys.find(k => String(k).includes('만기'));
              const tenorRaw = String(row[tenorKey] || '').trim();
              const t = parseTenorToYears(tenorRaw);
              const rate = rateKey ? Number(row[rateKey]) / 100 : 0;
              // '만기' 열이 있으면 실제 달력 만기일(휴일 이월 등이 이미 반영된 값)을 함께 전달
              // → 백엔드 부트스트랩이 라벨 T(0.25/1.5/…) 대신 실제 만기 기준 T를 사용하도록 함.
              // '만기' 열이 없으면(v5 포맷처럼 테너/금리만 있는 경우) 테너 라벨(tenor)을
              // 그대로 보내서, 백엔드가 평가일+테너로 실제 만기일을 직접 계산하게 한다.
              let maturityDate: string | undefined;
              if (matKey && row[matKey]) {
                const d = parseExcelDate(row[matKey]);
                if (!isNaN(d.getTime())) {
                  maturityDate = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
                }
              }
              return { t, rate, maturityDate, tenor: tenorRaw || undefined };
            }).filter(item => item.t > 0 && !isNaN(item.rate));
            if (onParRatesLoaded) onParRatesLoaded(irsParRates);
          }

          // 3. 파생상품(IRS) 파싱
          let parsedIRS: any[] = [];
          const irsSheetName = wb.SheetNames.find(n => n.includes('IRS'));
          
          if (irsSheetName) {
            const irsSheet = wb.Sheets[irsSheetName];
            const irsData = XLSX.utils.sheet_to_json(irsSheet);

            parsedIRS = irsData.map((row: any, index: number) => {
              const rawBook = String(row['PORTFOLIO명'] || '').trim();
              const bookName = rawBook.includes('파생') ? 'RP Fund' : rawBook;

              const pricingDate = new Date(baseDate);
              const maturityDate = parseExcelDate(row['만기일']);
              const nextCouponDate = parseExcelDate(row['차기지급일자']);
              const daysToMaturity = Math.max(0, differenceInDays(maturityDate, pricingDate));
              const t_maturity = daysToMaturity / 365;

              // 🚀 [수정된 코드] 마이너스 액면(미러 거래) 완벽 대응 로직
              const rawNotional = Number(row['현재액면(원화)']) || 0;
              const notional = Math.abs(rawNotional); // 시스템 계산을 위해 액면은 무조건 양수(절댓값)로 처리

              const sector = String(row['기초자산1']).includes('CD') ? 'IRS' : 'OIS';

              // 딜링룸 관행에 맞춘 기본 부호: 수취(+) = 1, 지급(-) = -1
              let direction = String(row['지급 수취']).trim() === '수취' ? 1 : -1; 

              // [핵심] 엑셀 원장의 액면이 마이너스라면, 포지션 방향을 완전히 반대로 뒤집음! (-200억 Pay -> +200억 Rec)
              if (rawNotional < 0) {
                direction = direction * -1;
              }

              const fixedRateStr = row['구조화쿠폰'] || row['계약이율'] || row['표면이율'] || row['고정금리'] || row['이율'];
              const couponRate = fixedRateStr ? Number(fixedRateStr) : 3.5;  

              const floatRateStr = row['변동쿠폰'] || row['변동금리'];
              const currentFloatRate = floatRateStr ? Number(floatRateStr) : 2.81;  

              const irsMaturityStr = `${maturityDate.getFullYear()}-${String(maturityDate.getMonth()+1).padStart(2,'0')}-${String(maturityDate.getDate()).padStart(2,'0')}`;

              // 시작일: '최초거래일 + 1일'(거래체결일 익일 = 계약상 효력발생일)을 최우선
              // 앵커로 사용한다. 파일의 '시작일' 컬럼과 종목명에 내재된 날짜는 롤링
              // 종목(이미 리셋을 거친 종목)의 경우 원래 계약 시작일이 아니라 '현재
              // 이자구간의 시작일'로 갱신되어 있을 수 있어(사내 시스템이 매 분기 롤링),
              // 이걸 스케줄 앵커로 쓰면 그 뒤 지급일이 하루 정도씩 밀린다(백엔드에서 실측
              // 확인). 반면 '최초거래일'은 거래 원장에서 절대 갱신되지 않는 고정값이라
              // 가장 신뢰할 수 있는 앵커 — 종목명 파싱(부차적 폴백)보다도 우선한다.
              const nameStartDate = parseNameStartDate(String(row['종목명'] || ''));
              let tradeDatePlus1Str: string | undefined;
              if (row['최초거래일']) {
                const td = parseExcelDate(row['최초거래일']);
                if (!isNaN(td.getTime())) {
                  const eff = new Date(td);
                  eff.setDate(eff.getDate() + 1);
                  tradeDatePlus1Str = `${eff.getFullYear()}-${String(eff.getMonth() + 1).padStart(2, '0')}-${String(eff.getDate()).padStart(2, '0')}`;
                }
              }
              let fileStartDateStr: string | undefined;
              if (row['시작일']) {
                const sd = parseExcelDate(row['시작일']);
                if (!isNaN(sd.getTime())) {
                  fileStartDateStr = `${sd.getFullYear()}-${String(sd.getMonth() + 1).padStart(2, '0')}-${String(sd.getDate()).padStart(2, '0')}`;
                }
              }
              const startDate = tradeDatePlus1Str || nameStartDate || fileStartDateStr;

              return {
                id: `irs-${index}`,
                name: String(row['종목명']) || '',
                book: bookName,
                bondType: 'swap',
                sector: sector,
                maturityDate: irsMaturityStr,
                startDate,
                notional: notional,
                evaluationAmount: Number(row['평가금액']) || 0,
                remainingDays: Math.round(t_maturity * 365),
                tenor: '10Y',
                frequency: 4,
                couponRate,
                direction,
                currentFloatRate,
                pvbp: 0,
                entryYield: 0,
                entryYieldPurchase: 0,
                durationWeight: 0,
                duration: t_maturity * 0.95 * direction,
                krdMap: {},
                nextFixingDate: nextCouponDate instanceof Date && !isNaN(nextCouponDate.getTime())
                  ? nextCouponDate.toISOString().slice(0, 10)
                  : null,
                expectedDeltaPnL: 0,
                expectedThetaPnL: 0
              };
            }).filter((item: any) =>
              item !== null &&
              item.notional > 0 &&
              item.remainingDays > 1
            );
          }

          const validPositions = [...parsedBonds, ...parsedIRS];
          
          console.log(`2. 파싱 완료! 총 ${validPositions.length}개 포지션 데이터 백엔드로 전송`);
          onDataLoaded(validPositions);

        } catch (error: any) {
          console.error('🚨 엑셀 파싱 오류:', error);
          alert(`엑셀 파일 파싱 중 오류가 발생했습니다!\n\n원인: ${error.message || '알 수 없는 오류'}\n데이터 형식을 다시 확인해주세요.`);
        } finally {
          // 로딩 UI 끄기 및 초기화
          setIsUploading(false);
          e.target.value = ''; // 동일한 파일 다시 업로드 가능하도록 초기화
        }
      };

      // FileReader 자체 오류 처리
      reader.onerror = () => {
        alert('파일을 브라우저에서 읽는 도중 오류가 발생했습니다.');
        setIsUploading(false);
        e.target.value = '';
      };

      reader.readAsBinaryString(file);
    }, 50); // 50ms 대기: 브라우저가 '파싱 중...' UI를 화면에 그릴 시간을 벌어줌
  };

  return (
    <div className="bg-gray-800 rounded-lg p-6 shadow-xl flex flex-col justify-center items-center h-full min-h-[120px]">
      <h2 className="text-lg font-semibold text-blue-300 mb-4">포트폴리오 업로드</h2>
      <label className={`cursor-pointer font-medium py-2 px-4 rounded transition flex items-center justify-center ${
        isUploading ? 'bg-gray-600 cursor-not-allowed' : 'bg-blue-600 hover:bg-blue-700'
      } text-white`}>
        {/* 업로드 상태에 따라 텍스트 동적 변경 */}
        <span>{isUploading ? '엑셀 파싱 및 분석 중... ⏳' : '엑셀 파일 선택'}</span>
        <input 
          type="file" 
          accept=".xlsx, .xls, .csv" 
          onChange={handleFileUpload} 
          className="hidden" 
          disabled={isUploading} 
        />
      </label>
    </div>
  );
}