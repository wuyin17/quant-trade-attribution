"""
脱敏演示版：组合策略回测与多参数调优流水线（Strategy Runner）
功能：
1. 构造仿真标的分钟/日线序列与期权价差价格序列；
2. 实现脱敏版双均线趋势过滤 + ATR 动态止盈止损策略逻辑；
3. 遍历多组 (止盈比例 l_up, 止损比例 l_down, 均线周期 ma_window) 参数组合；
4. 自动导出各参数组的 `*成交记录.csv`，并串联 extract_backtest_records 完成开平配对归因。
"""

import csv
import math
import os
import random
from datetime import datetime, timedelta

from extract_backtest_records import concat_df, to_excel
from greeks_calculator import ANNUAL_DAYS, bs_price_and_greeks, calculate_trading_days_to_expiry


def generate_synthetic_bars(n_bars: int = 240, seed: int = 42) -> list[dict]:
    random.seed(seed)
    start = datetime(2023, 11, 1, 9, 30, 0)
    price = 3500.0
    bars = []
    for i in range(n_bars):
        drift = 1.2 * math.sin(i / 18.0) + random.gauss(0.0, 12.0)
        open_p = price
        close_p = max(3200.0, open_p + drift)
        high_p = max(open_p, close_p) + abs(random.gauss(0, 6.0))
        low_p = min(open_p, close_p) - abs(random.gauss(0, 6.0))
        bars.append({
            "datetime": (start + timedelta(hours=i)).strftime("%Y-%m-%d %H:%M:%S"),
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "close": round(close_p, 2),
        })
        price = close_p
    return bars


def run_single_param_backtest(bars: list[dict], l_up: float, l_down: float, ma_window: int, option_end_days: int = 3) -> list[dict]:
    """运行单组参数的策略逻辑（含期权 BS 定价与临近到期强平），输出符合归因格式的成交记录。"""
    closes = [b["close"] for b in bars]
    expiry_dt = datetime(2023, 12, 15)
    trades = []
    pos_open = False
    entry_spread = 0.0
    entry_legs = ()
    lots = 2

    for i in range(max(ma_window, 20), len(bars)):
        ma_fast = sum(closes[i - 5 : i]) / 5.0
        ma_slow = sum(closes[i - ma_window : i]) / float(ma_window)
        atr = sum(bars[j]["high"] - bars[j]["low"] for j in range(i - 14, i)) / 14.0
        dt_str = bars[i]["datetime"]
        cur_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
        dte = calculate_trading_days_to_expiry(expiry_dt, cur_dt)
        t_yr = dte / ANNUAL_DAYS

        # 使用 BS 定价计算牛市看涨价差估值（低行权价看涨 - 高行权价看涨）
        spot = closes[i]
        strike_low = int(round(spot / 50.0) * 50)
        strike_high = strike_low + 100
        g_low = bs_price_and_greeks(spot, strike_low, 0.02, t_yr, 0.18, "C")
        g_high = bs_price_and_greeks(spot, strike_high, 0.02, t_yr, 0.18, "C")
        spread_price = round(max(100.0, (g_low["price"] - g_high["price"]) * 100.0), 2)

        if not pos_open and ma_fast > ma_slow * 1.002 and dte > option_end_days:
            pos_open = True
            entry_spread = spread_price
            leg1 = f"IO2312C{strike_low}"
            leg2 = f"IO2312C{strike_high}"
            entry_legs = (leg1, leg2, strike_low, strike_high)

            leg1_amt = round(g_low["price"] * 100.0, 2)
            leg2_amt = round(g_high["price"] * 100.0, 2)
            trades.append({"symbol": leg1, "datetime": dt_str, "方向": "多", "开平": "开", "数量": lots, "金额": leg1_amt})
            trades.append({"symbol": leg2, "datetime": dt_str, "方向": "空", "开平": "开", "数量": lots, "金额": leg2_amt})

        elif pos_open:
            leg1, leg2, k_low, k_high = entry_legs
            cur_g_low = bs_price_and_greeks(spot, k_low, 0.02, t_yr, 0.18, "C")
            cur_g_high = bs_price_and_greeks(spot, k_high, 0.02, t_yr, 0.18, "C")
            cur_spread = round(max(50.0, (cur_g_low["price"] - cur_g_high["price"]) * 100.0), 2)

            # ATR 动态缩放止盈止损阈值 + 临近到期强制平仓
            vol_scale = max(0.6, min(1.5, atr / 25.0))
            tp_target = entry_spread * (1.0 + l_up * vol_scale)
            sl_target = entry_spread * (1.0 - l_down * vol_scale)

            if cur_spread >= tp_target or cur_spread <= sl_target or dte <= option_end_days or i == len(bars) - 1:
                leg1_exit = round(cur_g_low["price"] * 100.0, 2)
                leg2_exit = round(cur_g_high["price"] * 100.0, 2)
                trades.append({"symbol": leg1, "datetime": dt_str, "方向": "空", "开平": "平", "数量": lots, "金额": leg1_exit})
                trades.append({"symbol": leg2, "datetime": dt_str, "方向": "多", "开平": "平", "数量": lots, "金额": leg2_exit})
                pos_open = False

    return trades


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    out_data_dir = os.path.join(base_dir, "sample_data", "TUNING_RUN", "IF_DEMO")
    os.makedirs(out_data_dir, exist_ok=True)

    bars = generate_synthetic_bars()
    param_grid = [
        (0.4, 0.2, 20),
        (0.6, 0.2, 20),
        (0.8, 0.3, 30),
        (1.0, 0.25, 30),
    ]

    for l_up, l_down, ma_win in param_grid:
        trades = run_single_param_backtest(bars, l_up, l_down, ma_win)
        csv_path = os.path.join(out_data_dir, f"{l_up}_{l_down}_{ma_win}成交记录.csv")
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["symbol", "datetime", "方向", "开平", "数量", "金额"])
            writer.writeheader()
            writer.writerows(trades)
        print(f"参数 ({l_up}, {l_down}, {ma_win}) 回测完成 -> 成交 {len(trades)} 笔")

    # 串联归因工具生成最终汇总
    raw_df = concat_df(os.path.dirname(out_data_dir))
    out_file = os.path.join(base_dir, "output", "tuning_summary.xlsx")
    summary = to_excel(raw_df, out_file, save_para=True)
    print("\n=== 策略调优全链路汇总结果 ===")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
