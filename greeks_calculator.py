"""
脱敏版：期权剩余交易日与 Black-Scholes Greeks 计算模块
对应原系统 calculate_bar_option_greeks.py / option_porfolio_engine.py 的核心定价与风险敞口计算逻辑。
纯 Python 标准库实现（无需 scipy/vnpy 依赖），支持：
1. 剔除周末与节假日计算精确剩余交易日（年化基准 240 交易日）；
2. Black-Scholes 期权理论价与 Greeks（Delta, Gamma, Theta, Vega）计算；
3. 二分法反推隐含波动率（Implied Volatility, IV）及组合 Cash Greeks 汇总。
"""

import math
from datetime import datetime, timedelta

ANNUAL_DAYS = 240


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def calculate_trading_days_to_expiry(
    expiry: datetime,
    current_dt: datetime,
    holidays: set[datetime] | None = None,
) -> int:
    """计算排除周末与指定节假日后的剩余交易日天数。"""
    holidays = holidays or set()
    cur = current_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    exp = expiry.replace(hour=0, minute=0, second=0, microsecond=0)
    days = 1
    while cur < exp:
        cur += timedelta(days=1)
        if cur.weekday() in (5, 6) or cur in holidays:
            continue
        days += 1
    return days


def bs_price_and_greeks(
    spot: float,
    strike: float,
    rate: float,
    t: float,
    vol: float,
    option_type: str = "C",
) -> dict[str, float]:
    """计算 Black-Scholes 理论价格及 Delta / Gamma / Theta / Vega。"""
    if t <= 0 or vol <= 0 or spot <= 0 or strike <= 0:
        intrinsic = max(0.0, spot - strike) if option_type == "C" else max(0.0, strike - spot)
        return {"price": intrinsic, "delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

    sqrt_t = math.sqrt(t)
    d1 = (math.log(spot / strike) + (rate + 0.5 * vol * vol) * t) / (vol * sqrt_t)
    d2 = d1 - vol * sqrt_t
    pdf_d1 = _norm_pdf(d1)
    disc = math.exp(-rate * t)

    if option_type.upper() == "C":
        price = spot * _norm_cdf(d1) - strike * disc * _norm_cdf(d2)
        delta = _norm_cdf(d1)
        theta = (-spot * pdf_d1 * vol / (2 * sqrt_t) - rate * strike * disc * _norm_cdf(d2)) / ANNUAL_DAYS
    else:
        price = strike * disc * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
        delta = _norm_cdf(d1) - 1.0
        theta = (-spot * pdf_d1 * vol / (2 * sqrt_t) + rate * strike * disc * _norm_cdf(-d2)) / ANNUAL_DAYS

    gamma = pdf_d1 / (spot * vol * sqrt_t)
    vega = spot * pdf_d1 * sqrt_t / 100.0
    return {
        "price": round(price, 4),
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta": round(theta, 4),
        "vega": round(vega, 4),
    }


def calculate_impv(
    market_price: float,
    spot: float,
    strike: float,
    rate: float,
    t: float,
    option_type: str = "C",
) -> float:
    """二分法反推隐含波动率（IV）。"""
    if market_price <= 0 or t <= 0:
        return 0.0
    low, high = 0.001, 3.0
    for _ in range(40):
        mid = 0.5 * (low + high)
        est = bs_price_and_greeks(spot, strike, rate, t, mid, option_type)["price"]
        if abs(est - market_price) < 1e-4:
            return round(mid, 4)
        if est < market_price:
            low = mid
        else:
            high = mid
    return round(0.5 * (low + high), 4)


if __name__ == "__main__":
    dt_now = datetime(2023, 11, 15, 10, 0)
    dt_exp = datetime(2023, 12, 15)
    dte = calculate_trading_days_to_expiry(dt_exp, dt_now)
    t_yr = dte / ANNUAL_DAYS
    res = bs_price_and_greeks(spot=3520.0, strike=3500.0, rate=0.02, t=t_yr, vol=0.18, option_type="C")
    iv = calculate_impv(res["price"], spot=3520.0, strike=3500.0, rate=0.02, t=t_yr, option_type="C")
    print(f"剩余交易日: {dte} 天 | BS 理论价与 Greeks: {res} | 反推 IV: {iv}")
