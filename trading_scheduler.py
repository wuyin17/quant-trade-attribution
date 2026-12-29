"""
脱敏版：自动化交易时段调度与委托/成交事件落盘模块
对应原系统 C:\\data\\auto_runui.py 的无人值守调度架构：
1. 分时段状态机（日盘 08:30-16:00 / 夜盘 20:30-23:59 启动，收盘窗口 04:30-08:00 / 16:30-20:00 安全停止）；
2. 进程守护与状态共享模式（演示安全启停与异常重启）；
3. 模拟 eOrder / eTrade 异步事件监听，按日期自动追加写入结构化 CSV 台账。
"""

import csv
import os
from datetime import datetime


def determine_session_action(now: datetime, is_running: bool) -> str:
    """根据当前时间判断调度器动作：START / STOP / HOLD。"""
    hm = now.hour * 60 + now.minute
    morning_start = 8 * 60 + 30 <= hm <= 16 * 60
    night_start = 20 * 60 + 30 <= hm <= 23 * 60 + 59
    afternoon_close = 16 * 60 + 30 < hm < 20 * 60
    morning_close = 4 * 60 + 30 < hm < 8 * 60

    if (morning_start or night_start) and not is_running:
        return "START_TRADER"
    if (afternoon_close or morning_close) and is_running:
        return "STOP_TRADER"
    return "HOLD"


class EventRecorder:
    """模拟 VeighNa EventEngine 监听 eOrder / eTrade 事件并按日落盘 CSV。"""

    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.order_strategy_map: dict[str, str] = {}

    def on_order_event(self, order: dict) -> str:
        self.order_strategy_map[order["vt_orderid"]] = order.get("strategy", "")
        day_str = order["datetime"][:10]
        day_dir = os.path.join(self.base_dir, day_str)
        os.makedirs(day_dir, exist_ok=True)
        path = os.path.join(day_dir, "委托记录.csv")
        self._append_csv(path, ["id", "策略", "合约", "方向", "开平", "时间", "价格", "委托数量", "状态"], {
            "id": order["vt_orderid"],
            "策略": order.get("strategy", ""),
            "合约": order["symbol"],
            "方向": order["direction"],
            "开平": order["offset"],
            "时间": order["datetime"],
            "价格": order["price"],
            "委托数量": order["volume"],
            "状态": order["status"],
        })
        return path

    def on_trade_event(self, trade: dict) -> str:
        strategy = self.order_strategy_map.get(trade["vt_orderid"], "")
        day_str = trade["datetime"][:10]
        day_dir = os.path.join(self.base_dir, day_str)
        os.makedirs(day_dir, exist_ok=True)
        path = os.path.join(day_dir, "成交记录.csv")
        self._append_csv(path, ["id", "策略", "合约", "方向", "开平", "时间", "价格", "数量", "合约乘数"], {
            "id": trade["vt_tradeid"],
            "策略": strategy,
            "合约": trade["symbol"],
            "方向": trade["direction"],
            "开平": trade["offset"],
            "时间": trade["datetime"],
            "价格": trade["price"],
            "数量": trade["volume"],
            "合约乘数": trade.get("size", 100),
        })
        return path

    @staticmethod
    def _append_csv(path: str, fieldnames: list[str], row: dict) -> None:
        is_new = not os.path.exists(path) or os.path.getsize(path) == 0
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if is_new:
                writer.writeheader()
            writer.writerow(row)


if __name__ == "__main__":
    sample_times = [
        datetime(2023, 11, 29, 8, 45),
        datetime(2023, 11, 29, 16, 40),
        datetime(2023, 11, 29, 20, 45),
    ]
    running = False
    for t in sample_times:
        act = determine_session_action(t, running)
        if act == "START_TRADER":
            running = True
        elif act == "STOP_TRADER":
            running = False
        print(f"{t.strftime('%H:%M')} -> 调度决策: {act} (运行状态={running})")
