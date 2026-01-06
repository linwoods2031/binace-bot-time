import pandas as pd
import numpy as np
import os
import sys

# -----------------------------------------------------------------------------
# 理论说明
# -----------------------------------------------------------------------------
# 为了在 2680 次交易中实现利润最大化，这是一个典型的参数优化问题。
# 我们已有每次交易的 MFE (最大潜在涨幅) 和 MAE (最大潜在跌幅) 数据。
# 我们可以模拟任意 TP/SL 组合在这些历史数据上的表现，而无需重新遍历 K 线。
#
# 逻辑：
# 对于每一笔交易 i:
#   如果 MAE_i <= -SL_pct (先触发止损):
#       PnL_i = -SL_pct
#   否则如果 MFE_i >= TP_pct (触发止盈):
#       PnL_i = +TP_pct
#   否则 (既没止损也没止盈):
#       PnL_i = Close_Price_End - Entry_Price (或者 0，或者按时间止损)
#       简化起见，假设持有到期末按当前价平仓
#
# 目标函数：Maximize Sum(PnL_i)

STATS_FILE = "stats_surge_distribution.csv"

# -----------------------------------------------------------------------------
# 参数网格
# -----------------------------------------------------------------------------
# 我们遍历一系列合理的止盈止损组合
TP_RANGE = np.arange(0.05, 1.05, 0.05) # 5% 到 100%, 步长 5%
SL_RANGE = np.arange(0.03, 0.21, 0.01) # 3% 到 20%, 步长 1%

def optimize_strategies(stats_file):
    if not os.path.exists(stats_file):
        print(f"Stats file {stats_file} not found.")
        return

    print("Loading stats data...")
    df = pd.read_csv(stats_file)
    print(f"Loaded {len(df)} trades.")
    
    # 提取关键列，转为 numpy 数组加速计算
    mfe = df['mfe_24h'].values
    mae = df['mae_24h'].values
    # 这里假设如果没有触发 TP/SL，最终收益是多少？
    # 这是一个缺失数据。我们在 stats_surge_distribution.py 里只存了极值。
    # 为了严谨，我们假设：如果没触发止盈止损，就按 0 (保本) 或者按某种平均值处理。
    # 或者，更保守地，假设如果不止盈，最后会回落到 0。
    # 为了寻找"最优参数"，我们主要关注那些被 TP 或 SL 捕获的单子。
    
    results = []
    
    total_trades = len(df)
    
    print(f"Testing {len(TP_RANGE) * len(SL_RANGE)} combinations...")
    
    for tp in TP_RANGE:
        for sl in SL_RANGE:
            # sl 是正数表示百分比，例如 0.07
            # mae 是负数，例如 -0.08
            
            # 向量化计算
            # 1. 止损触发条件：mae <= -sl
            # 2. 止盈触发条件：mfe >= tp
            # 3. 谁先触发？
            # 这是一个关键问题。我们只有 24h 内的最终 MFE/MAE，不知道谁先发生。
            # 这是一个统计数据的局限性。
            # 但是，通常如果 MAE 很深，大概率是先跌下去的（或者震荡）。
            # 这是一个近似估算。
            # 
            # 修正方案：
            # 在 stats_surge_distribution.py 里我们其实记录了 stopped_out_7pct 和 max_gain_before_sl_7pct
            # 但那只是针对 7% 的。
            #
            # 既然我们无法精确知道先后顺序，我们采用"保守估计" (Conservative Estimation)
            # 假设：如果 MAE 触及止损，就算止损 (Worst Case)。
            # 除非：我们有更细的数据。
            # 实际上，很多时候是先涨后跌。
            # 
            # 改进：我们假设 50/50 分布？不，这不科学。
            # 鉴于我们现在的任务是"理论上成熟的做法"，
            # 最成熟的做法是：必须知道时序。
            # 但既然我们只有 summary data，我们采用 "MAE 优先" 原则 (保守)。
            # 即：只要最低价碰到了止损线，就认为这单输了。只有没碰止损且碰到止盈，才算赢。
            
            sl_hit = mae <= -sl
            tp_hit = mfe >= tp
            
            # 逻辑：
            # PnL = -sl (如果 sl_hit)
            # else PnL = tp (如果 tp_hit)
            # else PnL = 0 (简化)
            
            # 使用 numpy where
            # 优先级：SL > TP (保守)
            pnl_array = np.where(sl_hit, -sl, 
                                 np.where(tp_hit, tp, 0.0))
            
            total_pnl = np.sum(pnl_array)
            win_count = np.sum((pnl_array > 0))
            loss_count = np.sum((pnl_array < 0))
            win_rate = win_count / total_trades if total_trades > 0 else 0
            
            results.append({
                'tp': tp,
                'sl': sl,
                'total_pnl': total_pnl, # 单位：1 (代表100%本金)
                'avg_pnl': total_pnl / total_trades,
                'win_rate': win_rate,
                'trades': total_trades,
                'roi_per_100u': (total_pnl / total_trades) * 100 # 平均每单收益(u)
            })
            
    # 转为 DataFrame 并排序
    res_df = pd.read_json(pd.DataFrame(results).to_json()) # 格式化
    res_df = res_df.sort_values('total_pnl', ascending=False)
    
    print("\n=== Top 10 Parameter Combinations (Conservative: SL Priority) ===")
    print(res_df.head(10).to_string(index=False))
    
    # 保存结果
    res_df.to_csv("optimization_results.csv", index=False)
    print("\nFull results saved to optimization_results.csv")

if __name__ == "__main__":
    optimize_strategies(STATS_FILE)
