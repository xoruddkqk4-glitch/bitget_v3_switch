# 2단계 청산 기준 개편 계획서: ATR 고점(저점) 트레일링 + 최소 이익 보존선

- **작성 일시 (KST)**: 2026-12-01 09:00
- **대상 프로젝트**: `week_00-bitget_v3_switch`
- **작업 모드**: `/ask` 계획서 작성 (소스 코드 미수정, `/apply` 승인 대기)

---

## 1. 배경 및 문제 진단

### 1.1 실전 발생 사례 (2026-12-01 KST, 전략 A 롱 Cycle #5)
- **05:58 KST (15:58 ET)**: SOXL 현물 `$39.91` (`전일비 +9.12%`)로 1단계 목표가(`SMA5 × 1.03 = $37.97`) 돌파 → 보유 물량 50% 선청산 후 잔여 50%(`7.45 Qty`) **2단계 트레일링 감시 돌입** (최소 보존선 `$37.98`).
- **06:03 KST (불과 5분 뒤)**: `06:00 KST` 마감 1시간봉 종가(`$39.67`)가 `1H SMA5($40.35) - 0.4%($40.18)` 아래로 마감되었다는 이유로 잔여 50%가 `$39.23`에 즉시 전량 청산됨.
- **핵심 원인**:
  1. **타임프레임·변동성 불일치**: 1단계는 일봉 스윙 전략인데 2단계는 최근 5시간 평균(`1H 5MA`, 버퍼 `0.4%`)을 사용해, 평소 시간당 `1~3%` 움직이는 SOXL(3배 레버리지)의 단순 장마감 차익실현 눌림(`-1.6%`)을 추세 이탈로 오판함.
  2. **돌입 시점 이미 이평선 하회 가능**: 장중 고점 대비 소폭 눌린 상태에서 15:58 ET 일봉 조건이 통과되면, 2분 뒤(16:00 ET / 06:00 KST) 마감되는 첫 1시간봉에서 곧바로 청산됨.

### 1.2 최근 2년(2024-01 ~ 2026-11) SOXL 실제 1시간봉(12,121개) 비교 시뮬레이션 결과
시간 지연을 인위적으로 두지 않고 **가격·변동성 구조**만으로 비교 검증한 결과:

| 2단계 청산 방식 | 총손익 ($) | 2단계 중앙 보유시간 | 2시간 이내 조기청산 비율 | 비고 |
|---|---:|---:|---:|---|
| **현행 실전 (`1H 5MA -0.4%` + 보존선)** | `+$948.1` | **`2.0시간`** | **`27 / 65 (41.5%)`** | 절반 가까이가 2시간 내 조기 청산 |
| **일봉 ATR(14) × 1.0 [무클램프] + 보존선** | `+$867.3` | `26.0시간` | `6 / 63 (9.5%)` | 폭락 직후 과거 고가 기준 달러 ATR 과대 왜곡 |
| **1시간봉 ATR(14) × 3.0 + 보존선** | `+$116.9` | `17.5시간` | `7 / 65 (10.8%)` | 장외 저유동성 구간 ATR 축소로 휩쏘 발생 |
| **제안안: 일봉 ATR(14) × 1.0 [클램프 3~12%] + 보존선** | **`+$1,036.8`** | **`26.0시간`** | **`6 / 64 (9.4%)`** | **수익 1위 + 조기청산 77% 감소** |

> **왜 상·하한 클램프(`3% ~ 12%`)가 필요한가?**
> SOXL이 단기간 급락(예: 2026년 11월 `$68 → $30`)하면 과거 `$68` 구간에서 발생한 달러 기준 일봉 ATR(`$9.87`)이 현재가(`$39.60`) 대비 **약 25%**까지 부풀어 오릅니다. 반대로 극단적 횡보장에서는 ATR이 지나치게 좁아질 수 있습니다. 따라서 트레일링 폭을 `clamp(일봉 ATR(14) × 배수, 최고가 × 3%, 최고가 × 12%)`로 제한하면 **장중 노이즈 방어(최소 3%)**와 **과거 폭락 왜곡 방지(최대 12%)**를 동시에 달성할 수 있습니다.

---

## 2. 목표 설계 (ATR 고점/저점 트레일링 + 최소 이익 보존선)

### 2.1 핵심 청산 수식 (시간 조건 0%, 100% 가격·변동성 기반)

1. **일봉 ATR(14) 산출 (현물 신호 스케일 → Bitget 선물 스케일 환산)**
   $$\text{TR}_t = \max\left(H_t - L_t,\; |H_t - C_{t-1}|,\; |L_t - C_{t-1}|\right), \quad \text{ATR}_{14} = \frac{1}{14}\sum_{k=0}^{13} \text{TR}_{t-k}$$
   - `DAILY_SIGNAL_SOURCE="ls"` 모드에서는 `base_price`와 동일하게 평가 시점 베이시스 비율(`exec_price / signal_price`)을 곱해 Bitget 선물 가격 단위(`trailing_atr`)로 저장합니다.
   - 다일간 2단계 트레일링 유지 시, 매일 일봉 재평가(`_handle_trailing_ratchet`)마다 최신 `trailing_atr`로 갱신합니다.

2. **2단계 최고가/최저가(`trailing_extreme`) 추적**
   - **돌입 시 초기화**:
     - 롱(`strategy_A`): `trailing_extreme = max(기준가, 1단계 부분청산 체결가)`
     - 숏(`strategy_B`): `trailing_extreme = min(기준가, 1단계 부분청산 체결가)` (양수 기준)
   - **5분 주기 감시 시 갱신**:
     - 5분 틱 사이의 순간 고점/저점 누락을 막기 위해, **`trailing_activated_ts` 이후 시작된 인트라데이 캔들의 고가(롱)/저가(숏)** 와 **실시간 현재가(`current_price`)** 를 함께 반영하여 유리한 방향으로만 `trailing_extreme`을 갱신합니다.
     - *주의*: 돌입 직후 같은 1시간봉에 포함된 **돌입 이전 시각의 고가/저가**가 섞이지 않도록 `candle_timestamp >= trailing_activated_ts`인 완성/진행 봉의 `high`/`low`만 반영합니다.

3. **유효 트레일링 폭(`eff_dist`) 및 최종 청산선(`effective_stop`)**
   $$\text{eff\_dist} = \min\Big(\max\big(\text{trailing\_atr} \times M,\; \text{trailing\_extreme} \times p_{\min}\big),\; \text{trailing\_extreme} \times p_{\max}\Big)$$
   *(기본값: 배수 $M = 1.0$, 최소 비율 $p_{\min} = 3\%$, 최대 비율 $p_{\max} = 12\%$, `trailing_atr <= 0`일 때 폴백 비율 $6\%$)*

   - **전략 A (롱 포지션)**:
     - 최소 이익 보존선: $\text{preservation\_floor} = \text{trailing\_base\_price} \times (1 - 0.002)$
     - ATR 고점 트레일링선: $\text{atr\_stop} = \text{trailing\_extreme} - \text{eff\_dist}$
     - **최종 유효 청산선**: $\text{effective\_stop} = \max(\text{preservation\_floor},\; \text{atr\_stop})$
     - **청산 조건**: `current_price <= effective_stop`
   - **전략 B (숏 포지션, 대칭)**:
     - 최소 이익 보존선: $\text{preservation\_ceiling} = \text{trailing\_base\_price} \times (1 + 0.002)$
     - ATR 저점 트레일링선: $\text{atr\_stop} = \text{trailing\_extreme} + \text{eff\_dist}$
     - **최종 유효 청산선**: $\text{effective\_stop} = \min(\text{preservation\_ceiling},\; \text{atr\_stop})$
     - **청산 조건**: `current_price >= effective_stop`

### 2.2 오늘(2026-12-01) 사례에 대입 시 동작 변화
- **05:58 KST 돌입**: `trailing_extreme = $39.92`, `preservation_floor = $37.90`, `eff_dist = $39.92 × 12% = $4.79` → 초기 `atr_stop = $35.13`, 유효 청산선 = `max($37.90, $35.13) = $37.90`.
- **06:03 KST (`$39.23`)**: 유효 청산선(`$37.90`) 위이므로 **5분 만의 조기 손절 없이 포지션 정상 유지**.
- **이후 시나리오**:
  - 주가가 `$44.00`까지 추가 반등 시 → `trailing_extreme = $44.00`, `atr_stop = $38.72 > $37.90`으로 청산선이 자동 상향되어 수익 잠금.
  - 반등 없이 재차 밀릴 시 → 최소 이익 보존선(`$37.90`)에서 방어 청산.

---

## 3. 파일별 상세 수정 계획

### 3.1 `config.py` 및 `.env.example` — 설정 상수 및 즉시 롤백 토글 추가
- `STAGE2_EXIT_MODE`: `"atr_trailing"` (기본값) | `"ma_cross"` (기존 `1H 5MA` 방식 즉시 롤백용 보존)
- `STAGE2_ATR_PERIOD`: `14` (일봉 ATR 산출 기간)
- `STAGE2_ATR_MULTIPLIER`: `1.0` (일봉 ATR 배수)
- `STAGE2_ATR_MIN_PCT`: `0.03` (고점/저점 대비 최소 트레일링 폭 `3.0%`)
- `STAGE2_ATR_MAX_PCT`: `0.12` (고점/저점 대비 최대 트레일링 폭 `12.0%`)
- `STAGE2_FALLBACK_TRAIL_PCT`: `0.06` (`trailing_atr` 미기록 레거시 상태 호환용 폴백 `6.0%`)
- `.env.example`에 위 환경변수 설명 및 기본값 주석 추가.

### 3.2 `strategy/indicator.py` — 일봉 ATR 산출 및 인트라데이 극값 추출 지원
1. **`IndicatorCalculator.calculate()`**:
   - 보정된 일봉 `high_series`, `low_series`, `close_series`를 이용해 True Range 및 `STAGE2_ATR_PERIOD`(기본 14일) 기준 `atr` 산출.
   - 반환 딕셔너리에 `'atr'`, `'atr_pct'` 필드 추가 및 `[Indicators]` 로그에 `ATR14: $X.XX (X.XX%)` 병기.
2. **`IndicatorCalculator.calculate_4h()`**:
   - `since_ts: int = 0` 선택 인자(또는 캔들 배열 기반 헬퍼)를 지원하여, `timestamp >= since_ts`인 캔들들의 최고가(`high_since_activated`) 및 최저가(`low_since_activated`)를 함께 반환하도록 확장 (5분 틱 사이의 고점/저점 누락 방지).

### 3.3 `manager/cycle_manager.py` 및 `state.example.json` — 트레일링 상태 영속화
1. **전략 상태 스키마 확장 (`_default_strategy_state`, `_load_state`, `reset_cycle`, `clear_trailing_mode`)**:
   - `"trailing_extreme": 0.0` (롱: 2단계 최고가, 숏: 2단계 최저가)
   - `"trailing_atr": 0.0` (Bitget 스케일 일봉 ATR)
   - 기존 `state.json` 로드 시 `setdefault`로 무중단 하위 호환 보장.
2. **`_SYNC_FIELDS` 확장**:
   - `"trailing_extreme"`, `"trailing_atr"`를 추가하여 대시보드 `STATE_SYNC`에 동기화.
3. **메서드 확장/신설**:
   - `set_trailing_mode(..., initial_extreme: float = 0.0, trailing_atr: float = 0.0)`: 돌입 시 초기 극값 및 환산 ATR 함께 기록.
   - `update_trailing_extreme(strategy_name: str, candidate_price: float) -> Tuple[bool, float, float]`:
     - 롱은 `candidate_price > old_extreme`일 때만, 숏은 `old_extreme <= 0 or candidate_price < old_extreme`일 때만 `state.json`을 저장 (변화가 없을 때는 불필요한 디스크 쓰기 및 `STATE_SYNC` 호출 생략).
   - `update_trailing_atr(strategy_name: str, new_atr: float)`: 일봉 재평가 시 최신 환산 ATR 반영.

### 3.4 `strategy/strategy_a_long.py` 및 `strategy/strategy_b_short.py` — 2단계 청산 판정 로직 개편
- `check_stage2_exit_signal()`에 `exit_mode`, `trailing_extreme`, `trailing_atr`, `atr_multiplier`, `atr_min_pct`, `atr_max_pct`, `fallback_trail_pct` 인자 추가 (기존 시그니처 기본값 유지로 하위 호환성 확보).
- **`exit_mode == "atr_trailing"` (기본)**:
  1. `eff_extreme`: `trailing_extreme`이 유효하면 `max(trailing_extreme, current_price)`(롱) / `min(trailing_extreme, current_price)`(숏), 미설정(0)이면 `current_price` 사용.
  2. `eff_dist` 계산 (ATR × 배수 + `[min_pct, max_pct]` 클램프, `trailing_atr <= 0`이면 `fallback_trail_pct` 적용).
  3. 롱은 `effective_stop = max(preservation_floor, eff_extreme - eff_dist)`, 숏은 `effective_stop = min(preservation_ceiling, eff_extreme + eff_dist)` 산출.
  4. 이탈 시 **원인이 'ATR 고점(저점) 트레일링선'인지 '최소 이익 보존선'인지 구분**하여 명확한 청산 사유 문자열 반환.
  5. 미이탈 시 현재가, 최고가(최저가), ATR 트레일링선, 최소 보존선, 최종 유효 청산선을 한눈에 볼 수 있는 상태 로그 문자열 반환.
- **`exit_mode == "ma_cross"` (롤백용)**:
  - 기존 완성봉/실시간 `1H 5MA` + 최소 보존선 로직 그대로 동작.

### 3.5 `manager/trader.py` 및 `main.py` — 파이프라인 연동 및 알림 문구 정비
1. **1단계 → 2단계 돌입 (`_evaluate_stage1_exit`, `_execute_stage1_partial_and_enter_stage2`)**:
   - `indicators.get('atr', 0.0)`을 `_to_exec_scale()`로 Bitget 가격 단위로 환산(`atr_exec`)하여 `set_trailing_mode()`에 전달.
   - 초기 `trailing_extreme`은 롱 `max(current_price, fill_price)`, 숏 `min(current_price, fill_price)`로 전달.
   - 텔레그램 1단계 선익절 알림(`half_notif`) 및 일봉 보고서(`action_detail`)의 `'2단계 매도 기준'` 문구를 `STAGE2_EXIT_MODE`에 따라 동적 표기:
     - `atr_trailing`: `ATR 트레일링(최고가 대비 일봉 ATR14×1.0, 3~12%) 또는 최저보존선($XX.XX) 이탈 시 잔량 청산`
2. **트레일링 중 일봉 재평가 (`_handle_trailing_ratchet`)**:
   - 기존 최소 보존선 래칫과 함께, 당일 새로 계산된 `atr_exec`가 유효하면 `cycles.update_trailing_atr()`로 최신 변동성 갱신.
3. **5분 주기 감시 (`process_stage2_monitoring`)**:
   - `IndicatorCalculator.calculate_4h(df_4h, since_ts=trailing_activated_ts)`로 돌입 이후 고가/저가를 조회하고 `current_price`와 합쳐 `cycles.update_trailing_extreme()` 수행.
   - 갱신된 `trailing_extreme`과 `trailing_atr`를 `check_stage2_exit_signal()`에 전달해 청산 판정.
4. **대시보드 일봉 지표 스냅샷 (`main.py` `build_daily_indicators_snapshot`)**:
   - `atr14`, `atr14_pct`, `stage2_exit_mode` 필드를 스냅샷에 추가.

---

## 4. 검증 계획 (`/apply` 실행 시 수행)

1. **정적 구문 검증 (Rule 2)**:
   - `python -m py_compile config.py strategy/indicator.py strategy/strategy_a_long.py strategy/strategy_b_short.py manager/cycle_manager.py manager/trader.py main.py`
2. **핵심 시나리오 단위 테스트**:
   - **시나리오 1 (오늘 2026-12-01 케이스 재현)**: 돌입가 `$39.92`, 보존선 `$37.98`(`floor $37.90`), 일봉 ATR `$9.87`(12% 클램프 → `$4.79`) 상태에서 5분 뒤 `$39.23` 및 1H 종가 `$39.67` 입력 시 **조기 청산되지 않고 유지(`False`)** 되는지 확인.
   - **시나리오 2 (고점 경신 및 ATR 트레일링 익절)**: 가격이 `$39.92 → $45.00`으로 상승했을 때 `trailing_extreme = $45.00`, 유효 청산선이 `$37.90 → $39.60`(`$45.00 × 0.88`, 또는 ATR `$4.79` 기준 `$40.21`)으로 상향되고, 이후 가격 하락 시 보존선보다 높은 가격에서 **ATR 트레일링 익절(`True`)** 되는지 확인.
   - **시나리오 3 (반등 실패 시 보존선 방어)**: 고점 경신 없이 `$37.85`로 하락 시 **최소 이익 보존선(`$37.90`) 방어 청산(`True`)** 작동 확인.
   - **시나리오 4 (전략 B 숏 대칭 검증)**: 저점 경신 시 `trailing_extreme` 하향 갱신 및 상향 되돌림 시 ATR 트레일링 / 보존선 청산 확인.
   - **시나리오 5 (`STAGE2_EXIT_MODE=ma_cross` 롤백 및 레거시 `state.json` 로드 호환성)**: `trailing_extreme=0, trailing_atr=0`인 기존 상태 파일에서도 예외 없이 폴백 동작하는지 확인.
