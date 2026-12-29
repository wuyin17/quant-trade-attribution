"""
量化策略多参数回测成交记录聚合与开平配对归因工具
功能：
1. 递归扫描指定目录下所有 `*成交记录.csv` 文件，自动提取标的名称与回测参数组合；
2. 按合约与交易方向完成多腿开平仓数量归零配对（处理分批开平与组合腿）；
3. 计算每组参数的 总收益、胜率、盈亏比、单笔最大回撤、交易次数 等核心指标，导出多 Sheet Excel 报告。
"""

import os
import pandas as pd


def concat_df(data_dir: str) -> pd.DataFrame:
    df_list = []
    for dirpath, _, filenames in os.walk(data_dir):
        for file in sorted(filenames):
            if "成交记录" not in file or not file.endswith(".csv"):
                continue
            file_path = os.path.join(dirpath, file)
            symbol = os.path.basename(dirpath)
            try:
                temp_df = pd.read_csv(file_path)
                if temp_df.empty:
                    continue
                temp_df["合约"] = symbol
                temp_df["回测参数"] = file.split("成交记录")[0]
                df_list.append(temp_df)
            except pd.errors.EmptyDataError:
                print(f"跳过空文件: {file_path}")
    if not df_list:
        raise FileNotFoundError(f"在 {data_dir} 下未找到有效的 *成交记录.csv 文件")
    return pd.concat(df_list, ignore_index=True)


def extract_trade_pnl(df: pd.DataFrame) -> pd.DataFrame:
    temp_df = df.copy()
    temp_df2 = temp_df.copy(deep=True)
    temp_df2["合约单笔盈亏"] = pd.NA

    for _, g_df in temp_df2.groupby("symbol"):
        index = g_df.index
        c = index[0]
        for i in index:
            if g_df.loc[c:i, "交易手数"].sum() == 0:
                temp_df2.loc[c, "合约单笔盈亏"] = g_df.loc[c:i, "交易金额"].sum()
                c = None
            elif c is None:
                c = i

    temp_df3 = temp_df2[temp_df2["合约单笔盈亏"].notna()].copy()
    if not temp_df3.empty:
        temp_df3["rolling1"] = temp_df3["合约单笔盈亏"].rolling(2).sum().shift(-1)
        temp_df3["rolling2"] = temp_df3["合约单笔盈亏"].rolling(window=2, step=2, min_periods=1, center=True).sum()
        temp_df3["rolling2"] = temp_df3["rolling2"].apply(lambda x: 0.0 if x == x else x)
        temp_df3["单笔盈亏"] = temp_df3["rolling1"] + temp_df3["rolling2"]
        temp_df.loc[temp_df3.index, "单笔盈亏"] = temp_df3["单笔盈亏"]

    return temp_df


def analyze_trades(df: pd.DataFrame) -> dict:
    profit_df = df[df["单笔盈亏"] > 0]["单笔盈亏"]
    loss_df = df[df["单笔盈亏"] < 0]["单笔盈亏"]
    zero_df = df[df["单笔盈亏"] == 0]["单笔盈亏"]

    profit_count = int(profit_df.count())
    loss_count = int(loss_df.count())
    zero_count = int(zero_df.count())
    total_valid = profit_count + loss_count + zero_count

    profit_avg = float(profit_df.mean()) if profit_count > 0 else 0.0
    loss_avg = float(loss_df.mean()) if loss_count > 0 else 0.0
    loss_max = float(loss_df.min()) if loss_count > 0 else 0.0
    profit_rate = round(profit_count / total_valid, 4) if total_valid > 0 else 0.0
    pnl_ratio = round(abs(profit_avg / loss_avg), 2) if loss_avg != 0 else float("inf")
    total_return = round(float(df["单笔盈亏"].sum()), 2)
    total_count = int(df["单笔盈亏"].count())

    return {
        "总收益": total_return,
        "胜率": profit_rate,
        "单笔最大回撤": round(loss_max, 2),
        "盈亏比": pnl_ratio,
        "总交易次数": total_count,
        "盈利笔数": profit_count,
        "平均单笔盈利": round(profit_avg, 2),
        "亏损笔数": loss_count,
        "平均单笔亏损": round(loss_avg, 2),
        "平盘笔数": zero_count,
    }


def to_excel(df: pd.DataFrame, file_path: str, save_para: bool = True) -> pd.DataFrame:
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    temp_df = df.loc[:, ["合约", "回测参数", "symbol", "datetime", "方向", "开平", "数量", "金额"]].copy()
    temp_df["正负"] = temp_df["方向"].apply(lambda x: -1 if x == "多" else 1)
    temp_df["交易金额"] = temp_df["金额"] * temp_df["正负"] * temp_df["数量"]
    temp_df["交易手数"] = temp_df["开平"].apply(lambda x: -1 if x == "开" else 1) * temp_df["数量"]
    temp_df["type"] = temp_df["symbol"].apply(lambda x: "P" if "P" in str(x)[3:] else "C")
    temp_df["单笔盈亏"] = pd.NA

    if temp_df["回测参数"].nunique() > 1:
        para_df = pd.DataFrame(temp_df["回测参数"].str.split("_", expand=True))
        cols_to_drop = [col for col in para_df.columns if para_df[col].nunique() == 1]
        para_df_final = para_df.drop(columns=cols_to_drop)
        if not para_df_final.empty:
            temp_df["回测参数"] = para_df_final.apply(lambda x: "_".join(x), axis=1)

    summary_list = []
    detail_sheets = {}
    for para, para_df in temp_df.groupby("回测参数"):
        para_df = para_df.reset_index(drop=True)
        profit_df = extract_trade_pnl(para_df)
        if save_para:
            detail_sheets[str(para)[:31]] = profit_df
        summary_result = analyze_trades(profit_df)
        summary_result["回测参数"] = para
        summary_list.append(summary_result)

    summary_df = pd.DataFrame(summary_list)

    try:
        with pd.ExcelWriter(file_path) as writer:
            df.to_excel(writer, index=False, sheet_name="原始成交记录")
            for sheet_name, sheet_df in detail_sheets.items():
                sheet_df.to_excel(writer, index=False, sheet_name=sheet_name)
            summary_df.to_excel(writer, index=False, sheet_name="结果汇总")
    except ModuleNotFoundError:
        csv_fallback = os.path.splitext(file_path)[0] + ".csv"
        summary_df.to_csv(csv_fallback, index=False, encoding="utf-8-sig")
        print(f"提示: 未安装 openpyxl，已自动降级导出 CSV 汇总至 {csv_fallback}")

    return summary_df


if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base_dir, "sample_data", "DEMO_STRATEGY")
    out_file = os.path.join(base_dir, "output", "backtest_summary.xlsx")

    raw_df = concat_df(data_dir)
    summary = to_excel(raw_df, out_file, save_para=True)
    print("\n=== 多参数回测成交归因汇总 ===")
    print(summary.to_string(index=False))
    print(f"\nExcel 报告已导出至: {out_file}")
