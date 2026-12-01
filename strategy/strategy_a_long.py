"""
strategy/strategy_a_long.py
A 전략: Long DCA 매매 전략 모듈 (PRD 섹션 3)
하락 조건 발생 시 더미 소진 후 분할 롱 진입 -> 60일선 조건부 독립 익절
"""

from typing import Dict, Any, Tuple
from strategy.base import BaseStrategy
from config import (
    ENTRY_DAILY_DIRECTION_FILTER,
    LONG_BEARISH_CANDLE_PCT,
    LONG_DAILY_DROP_PCT,
    DRAWDOWN_THRESHOLD,
    LONG_EXIT_RISING_SMA,
    LONG_EXIT_FALLING_SMA_MILD,
    LONG_EXIT_FALLING_SMA_DEEP,
    BREAKEVEN_GUARD_ENABLED,
    BREAKEVEN_GUARD_MIN_PCT,
    STAGE2_EXIT_MODE,
    STAGE2_ATR_MULTIPLIER,
    STAGE2_ATR_MIN_PCT,
    STAGE2_ATR_MAX_PCT,
    STAGE2_FALLBACK_TRAIL_PCT,
    STAGE2_SIGNAL_MODE,
    STAGE2_MA_BUFFER_PCT,
    TIMEFRAME_4H,
    HYBRID_TRAILING_MIN_PNL_PCT
)


class StrategyALong(BaseStrategy):
    """
    Long DCA 전략 구현체
    """
    def __init__(self):
        super().__init__(name="strategy_A")

    def check_entry_signal(
        self,
        current_candle: Dict[str, Any],
        prev_candle: Dict[str, Any]
    ) -> Tuple[bool, str]:
        """
        롱 진입 조건:
        - (ENTRY_DAILY_DIRECTION_FILTER=True 시 필수) 전일 대비 하락: daily_change < 0.0
        - OR 조건:
          1) 당일 음봉 <= -1.5% (종가 / 시가 - 1 <= -0.015)
          2) 전일 대비 등락률 <= -3.0% (종가 / 전일종가 - 1 <= -0.030)
        """
        candle_change = current_candle.get('candle_change', 0.0)
        daily_change = current_candle.get('daily_change', 0.0)

        is_bearish = candle_change <= LONG_BEARISH_CANDLE_PCT
        is_daily_drop = daily_change <= LONG_DAILY_DROP_PCT

        if ENTRY_DAILY_DIRECTION_FILTER and daily_change >= 0.0:
            if is_bearish:
                return False, f"전일비 상승/보합으로 롱 진입 차단(전일비 {daily_change*100:+.2f}% >= 0.0%, 음봉 {candle_change*100:+.2f}% 무시)"
            return False, f"음봉 하락 미달({candle_change*100:+.2f}% > {LONG_BEARISH_CANDLE_PCT*100:.1f}%) & 전일비 급락 미달({daily_change*100:+.2f}% > {LONG_DAILY_DROP_PCT*100:.1f}%)"

        if is_bearish and is_daily_drop:
            return True, f"음봉 하락({candle_change*100:+.2f}% <= {LONG_BEARISH_CANDLE_PCT*100:.1f}%) 및 전일비 급락({daily_change*100:+.2f}% <= {LONG_DAILY_DROP_PCT*100:.1f}%) 동시 충족"
        elif is_bearish:
            return True, f"음봉 하락 충족({candle_change*100:+.2f}% <= {LONG_BEARISH_CANDLE_PCT*100:.1f}%, 전일비: {daily_change*100:+.2f}%)"
        elif is_daily_drop:
            return True, f"전일비 급락 충족({daily_change*100:+.2f}% <= {LONG_DAILY_DROP_PCT*100:.1f}%, 캔들: {candle_change*100:+.2f}%)"

        return False, f"음봉 하락 미달({candle_change*100:+.2f}% > {LONG_BEARISH_CANDLE_PCT*100:.1f}%) & 전일비 급락 미달({daily_change*100:+.2f}% > {LONG_DAILY_DROP_PCT*100:.1f}%)"

    def check_stage1_exit_signal(
        self,
        current_price: float,
        indicators: Dict[str, Any],
        cycle_info: Dict[str, Any],
        pnl_price: float = 0.0
    ) -> Tuple[bool, str, str, float]:
        """
        롱 1차 청산 신호 평가 (일봉 마감 시점):
        - current_price: 목표가 도달 판정가 (미국 현물 또는 Bitget 일봉)
        - pnl_price: 평단 대비 수익률·본전 가드 비교가 (Bitget 선물, 0이면 current_price 사용)
        Returns:
            Tuple[is_met, action_type, reason, target_price]
            - action_type: 'ENTER_STAGE2' (상승장/과낙폭 익절), 'IMMEDIATE_EXIT' (완만한 하락 본탈), 'NONE'
            - 완만한 하락 본탈: 현재가가 SMA5*0.99 이상으로 '회복'했을 때 즉시 청산 (반등 시 탈출)
        """
        total_qty = cycle_info.get('total_qty', 0.0)
        executed_units = cycle_info.get('executed_units', 0)
        dummy_count = cycle_info.get('dummy_count', 0)
        if total_qty <= 0 and executed_units <= 0 and dummy_count <= 0:
            return False, "NONE", "롱 포지션 및 더미 미보유 (청산 조건 패스)", 0.0

        is_dummy_only = (total_qty <= 0 and executed_units <= 0 and dummy_count > 0)
        sma5 = indicators.get('sma5', 0.0)
        is_sma60_rising = indicators.get('is_sma60_rising', False)
        drawdown_rate = indicators.get('drawdown_rate', 0.0)
        tf_tag = str(TIMEFRAME_4H).upper()
        stage2_label = "2단계 ATR 트레일링 감시 돌입" if STAGE2_EXIT_MODE == "atr_trailing" else f"2단계 {tf_tag} 5MA 감시 돌입"

        if is_sma60_rising:
            target_price = sma5 * LONG_EXIT_RISING_SMA
            is_met = current_price >= target_price
            if is_dummy_only:
                action = "CLEAR_DUMMY" if is_met else "NONE"
                reason = (
                    f"60일선 상승 중: 더미 {dummy_count}차 상태에서 목표가(${target_price:,.2f}) 도달 (더미 초기화 및 싸이클 종료)"
                    if is_met else
                    f"60일선 상승 중: 더미 {dummy_count}차 유지 (현재가 < 목표가 ${target_price:,.2f})"
                )
                return is_met, action, reason, target_price
            action = "ENTER_STAGE2" if is_met else "NONE"
            reason = f"60일선 상승 중: 일봉 SMA5*1.02 목표가(${target_price:,.2f}) 도달 ({stage2_label})"
            return is_met, action, reason, target_price
        else:
            if drawdown_rate > DRAWDOWN_THRESHOLD:
                # 완만한 하락장: 목표가 도달 시 스마트 하이브리드 익절/본탈 판정
                target_price = sma5 * LONG_EXIT_FALLING_SMA_MILD
                is_met = current_price >= target_price
                if is_dummy_only:
                    action = "CLEAR_DUMMY" if is_met else "NONE"
                    reason = (
                        f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 더미 {dummy_count}차 상태에서 목표가(${target_price:,.2f}) 회복 (더미 초기화 및 싸이클 종료)"
                        if is_met else
                        f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 더미 {dummy_count}차 유지 (현재가 < 목표가 ${target_price:,.2f})"
                    )
                    return is_met, action, reason, target_price

                if not is_met:
                    return False, "NONE", f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 현재가 < SMA5*0.99 목표가(${target_price:,.2f})", target_price

                avg_price = float(cycle_info.get('avg_price', 0.0) or 0.0)
                pnl_px = float(pnl_price) if pnl_price and pnl_price > 0 else current_price
                current_pnl_pct = ((pnl_px / avg_price) - 1.0) * 100.0 if avg_price > 0 else 0.0

                # 스마트 하이브리드 익절: 수익률이 기준치 이상이면 2단계 트레일링으로 추세 추종
                if current_pnl_pct >= HYBRID_TRAILING_MIN_PNL_PCT:
                    action = "ENTER_STAGE2"
                    reason = (
                        f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 현재가 ≥ SMA5*0.99 목표가(${target_price:,.2f}) 회복 "
                        f"& 고수익 달성({current_pnl_pct:+.2f}% >= +{HYBRID_TRAILING_MIN_PNL_PCT:.1f}%) → {stage2_label}"
                    )
                    return True, action, reason, target_price

                # 본전 가드 (선택 옵션)
                if BREAKEVEN_GUARD_ENABLED:
                    guard_price = avg_price * (1.0 + BREAKEVEN_GUARD_MIN_PCT)
                    if avg_price > 0 and pnl_px < guard_price:
                        return False, "NONE", (
                            f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 현재가 ≥ SMA5*0.99 목표가(${target_price:,.2f}) 회복 | "
                            f"본전 가드 미달(Bitget가 ${pnl_px:,.2f} < 평단×{1.0 + BREAKEVEN_GUARD_MIN_PCT:.3f} ${guard_price:,.2f}) → 보유 유지"
                        ), target_price

                # 수익률 기준치 미만인 경우: 기존대로 안전 즉시 본탈
                action = "IMMEDIATE_EXIT"
                reason = (
                    f"60일선 하락장 & 완만한 하락({drawdown_rate*100:.1f}% > -30%): 현재가 ≥ SMA5*0.99 목표가(${target_price:,.2f}) 회복 "
                    f"(수익률 {current_pnl_pct:+.2f}% < +{HYBRID_TRAILING_MIN_PNL_PCT:.1f}%) → 즉시 본탈"
                )
                return True, action, reason, target_price
            else:
                # 깊은 하락장: 반등 익절 (2단계 감시)
                target_price = sma5 * LONG_EXIT_FALLING_SMA_DEEP
                is_met = current_price >= target_price
                if is_dummy_only:
                    action = "CLEAR_DUMMY" if is_met else "NONE"
                    reason = (
                        f"60일선 하락장 & 과낙폭({drawdown_rate*100:.1f}% <= -30%): 더미 {dummy_count}차 상태에서 목표가(${target_price:,.2f}) 도달 (더미 초기화 및 싸이클 종료)"
                        if is_met else
                        f"60일선 하락장 & 과낙폭({drawdown_rate*100:.1f}% <= -30%): 더미 {dummy_count}차 유지 (현재가 < 목표가 ${target_price:,.2f})"
                    )
                    return is_met, action, reason, target_price
                action = "ENTER_STAGE2" if is_met else "NONE"
                reason = f"60일선 하락장 & 과낙폭({drawdown_rate*100:.1f}% <= -30%): SMA5*1.03 목표가(${target_price:,.2f}) 도달 (2단계 반등 감시 돌입)"
                return is_met, action, reason, target_price

    def check_stage2_exit_signal(
        self,
        current_price: float,
        indicators_4h: Dict[str, Any],
        trailing_base_price: float,
        buffer_pct: float = 0.002,
        trailing_activated_ts: int = 0,
        signal_mode: str = STAGE2_SIGNAL_MODE,
        ma_buffer_pct: float = STAGE2_MA_BUFFER_PCT,
        exit_mode: str = STAGE2_EXIT_MODE,
        trailing_extreme: float = 0.0,
        trailing_atr: float = 0.0,
        atr_multiplier: float = STAGE2_ATR_MULTIPLIER,
        atr_min_pct: float = STAGE2_ATR_MIN_PCT,
        atr_max_pct: float = STAGE2_ATR_MAX_PCT,
        fallback_trail_pct: float = STAGE2_FALLBACK_TRAIL_PCT
    ) -> Tuple[bool, str]:
        """
        롱 2단계 트레일링 매도 평가 (5분 주기 감시):
        - atr_trailing(기본):
          effective_stop = max(최소 이익 보존선, 2단계 최고가 - clamp(일봉 ATR × 배수, 최고가×min_pct, 최고가×max_pct))
          current_price <= effective_stop 시 즉시 청산
        - ma_cross(롤백용):
          1) 최소 이익 보존선 하회 (실시간가)
          2) 1시간봉(또는 설정 타임프레임) 5MA 하향 이탈
        """
        preservation_floor = trailing_base_price * (1.0 - buffer_pct) if trailing_base_price > 0 else 0.0
        mode_norm = str(exit_mode or STAGE2_EXIT_MODE).strip().lower()

        if mode_norm == "atr_trailing":
            eff_extreme = max(float(trailing_extreme or 0.0), float(current_price or 0.0))
            if trailing_atr and trailing_atr > 0 and eff_extreme > 0:
                raw_dist = float(trailing_atr) * float(atr_multiplier)
                min_dist = eff_extreme * float(atr_min_pct)
                max_dist = eff_extreme * float(atr_max_pct)
                eff_dist = min(max(raw_dist, min_dist), max_dist)
                dist_pct = (eff_dist / eff_extreme) * 100.0
                if raw_dist > max_dist:
                    dist_note = f"ATR×{atr_multiplier:g} 상한클램프 {dist_pct:.1f}%"
                elif raw_dist < min_dist:
                    dist_note = f"ATR×{atr_multiplier:g} 하한클램프 {dist_pct:.1f}%"
                else:
                    dist_note = f"ATR×{atr_multiplier:g}={dist_pct:.1f}%"
            else:
                eff_dist = eff_extreme * float(fallback_trail_pct)
                dist_pct = float(fallback_trail_pct) * 100.0
                dist_note = f"폴백 {dist_pct:.1f}%"

            atr_stop = max(0.0, eff_extreme - eff_dist) if eff_extreme > 0 else 0.0
            effective_stop = max(preservation_floor, atr_stop)
            if effective_stop > 0 and current_price <= effective_stop:
                if atr_stop > preservation_floor:
                    return True, (
                        f"ATR 고점 트레일링 스톱(${atr_stop:,.2f}) 하회 "
                        f"(현재가 ${current_price:,.2f} | 최고가 ${eff_extreme:,.2f} - ${eff_dist:,.2f}[{dist_note}], "
                        f"보존선 ${preservation_floor:,.2f})"
                    )
                return True, (
                    f"최소 이익 보존선(${preservation_floor:,.2f}) 하회 발생 "
                    f"(보존선 방어 청산 | 현재가 ${current_price:,.2f}, 최고가 ${eff_extreme:,.2f}, ATR선 ${atr_stop:,.2f})"
                )
            return False, (
                f"추세 유지 중 [ATR트레일링] (현재가: ${current_price:,.2f}, 최고가: ${eff_extreme:,.2f}, "
                f"유효청산선: ${effective_stop:,.2f} [ATR선 ${atr_stop:,.2f}({dist_note}) / 보존선 ${preservation_floor:,.2f}])"
            )

        tf_raw = str(indicators_4h.get('timeframe') or TIMEFRAME_4H).lower()
        tf_tag = tf_raw.upper()
        tf_kr = f"{tf_raw[:-1]}시간봉" if tf_raw.endswith("h") else tf_tag

        if preservation_floor > 0 and current_price <= preservation_floor:
            return True, f"최소 이익 보존선(${preservation_floor:,.2f}) 하회 발생 (익절 방어 청산)"

        if signal_mode == "realtime":
            sma5_4h = float(indicators_4h.get('sma5_4h', 0.0) or 0.0)
            ma_floor_rt = sma5_4h * (1.0 - ma_buffer_pct) if sma5_4h > 0 else 0.0
            if ma_floor_rt > 0 and current_price < ma_floor_rt:
                return True, f"{tf_kr} 5MA 이탈 기준(${ma_floor_rt:,.2f}, 5MA ${sma5_4h:,.2f}) 하향 이탈 발생 (실시간 기준, 추세 꺾임 익절)"
            return False, f"추세 유지 중 [실시간] (현재가: ${current_price:,.2f}, {tf_tag} SMA5: ${sma5_4h:,.2f}, 이탈기준: ${ma_floor_rt:,.2f}, 보존선: ${preservation_floor:,.2f})"

        closed_close = float(indicators_4h.get('closed_close', 0.0) or 0.0)
        closed_sma5 = float(indicators_4h.get('closed_sma5_4h', 0.0) or 0.0)
        closed_ma_floor = closed_sma5 * (1.0 - ma_buffer_pct) if closed_sma5 > 0 else 0.0
        closed_ts = int(indicators_4h.get('closed_candle_close_ts', 0) or 0)
        closed_dt = indicators_4h.get('closed_candle_close_dt', '')
        is_fresh = closed_ts > int(trailing_activated_ts or 0)
        if closed_ma_floor > 0 and is_fresh and closed_close < closed_ma_floor:
            return True, (
                f"{tf_kr} 완성봉({closed_dt} 마감) 종가 ${closed_close:,.2f} < 5MA 이탈기준 ${closed_ma_floor:,.2f} "
                f"(5MA ${closed_sma5:,.2f} -{ma_buffer_pct*100:g}%) 하향 이탈 (추세 꺾임 익절)"
            )

        wait_txt = "" if is_fresh else f" | 트레일링 돌입 이후 마감된 {tf_tag}봉 대기 중"
        return False, (
            f"추세 유지 중 [완성봉] (현재가: ${current_price:,.2f}, {tf_tag} 완성봉 종가: ${closed_close:,.2f}, "
            f"완성봉 SMA5: ${closed_sma5:,.2f}, 이탈기준: ${closed_ma_floor:,.2f}, 보존선: ${preservation_floor:,.2f}{wait_txt})"
        )

    def check_exit_signal(
        self,
        current_price: float,
        indicators: Dict[str, Any],
        cycle_info: Dict[str, Any]
    ) -> Tuple[bool, str, float]:
        """기존 인터페이스 호환용 래퍼 (1차 신호 기준)"""
        is_met, action, reason, target = self.check_stage1_exit_signal(current_price, indicators, cycle_info)
        return is_met, reason, target
