# Quant-Trade-Attribution

面向多合约 / 期权价差组合量化策略的 **无人值守调度、期权定价与 Greeks 计算、策略参数调优及成交配对归因全链路工具**。

本项目提炼并脱敏复现了真实量化交易系统中的四大核心工程环节：
1. **分时段无人值守调度与异步事件落盘**（日/夜盘自动启停 + 委托/成交按日持久化）；
2. **期权剩余交易日与 Black-Scholes Greeks 引擎**（剔除周末/节假日 + 二分法反推 IV）；
3. **期权价差组合策略回测与多参数网格调优**（双均线趋势过滤 + ATR 动态止盈止损 + 到期强平）；
4. **多参数成交记录开平配对归因**（组合腿合并、胜率/盈亏比/单笔最大回撤自动统计）。

---

## 1. 全链路架构

```mermaid
flowchart LR
    S["trading_scheduler.py: 日/夜盘调度与事件落盘"] --> G["greeks_calculator.py: BS 定价 / IV / 剩余交易日"]
    G --> R["strategy_runner.py: 双均线 + ATR 风控 + 多参数调优"]
    R --> C["自动导出多参数 *成交记录.csv"]
    C --> A["extract_backtest_records.py: 多腿开平配对归因"]
    A --> O["输出总收益 / 胜率 / 盈亏比 / 单笔最大回撤汇总"]
```

---

## 2. 示例运行输出（`python strategy_runner.py`）

基于脱敏仿真行情与 BS 期权定价遍历 4 组 `(止盈比例 l_up, 止损比例 l_down, 均线周期 ma_window)` 参数：

| 回测参数 | 总收益 | 胜率 | 单笔最大回撤 | 盈亏比 | 总交易次数 | 盈利笔数 | 亏损笔数 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.4_0.2_20` | -1662.28 | 25.00% | -1777.48 | 1.91 | 4 | 1 | 3 |
| `0.6_0.2_20` | -1037.88 | 25.00% | -1481.60 | 2.25 | 4 | 1 | 3 |
| `0.8_0.3_30` | -4077.08 | 0.00% | -2300.24 | 0.00 | 2 | 0 | 2 |
| `1.0_0.25_30` | -5269.38 | 0.00% | -1984.26 | 0.00 | 3 | 0 | 3 |

---

## 3. 目录结构

```text
quant-trade-attribution/
├── trading_scheduler.py          # 分时段自动化交易调度状态机与事件落盘器
├── greeks_calculator.py          # 剩余交易日计算、BS 定价、Greeks 与 IV 反推
├── strategy_runner.py            # 期权牛市价差策略回测与多参数网格调优流水线
├── extract_backtest_records.py   # 多参数成交记录聚合、开平配对与绩效归因脚本
├── requirements.txt              # 依赖清单 (pandas, openpyxl)
├── .gitignore
└── sample_data/
    ├── DEMO_STRATEGY/IF_DEMO/    # 静态示例成交记录
    └── TUNING_RUN/IF_DEMO/       # strategy_runner.py 调优生成的成交记录
```

---

## 4. 快速运行

```bash
pip install -r requirements.txt

# 1. 验证期权 BS 定价与剩余交易日计算
python greeks_calculator.py

# 2. 验证分时段调度状态机
python trading_scheduler.py

# 3. 运行策略回测 + 多参数调优 + 成交归因全链路
python strategy_runner.py
```
