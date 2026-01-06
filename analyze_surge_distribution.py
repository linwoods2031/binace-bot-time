import pandas as pd
import numpy as np
import os
import sys

# -----------------------------------------------------------------------------
# 配置参数
# -----------------------------------------------------------------------------
# 入场参数
SURGE_THRESHOLD = 0.07      # 15分钟涨幅阈值 (7%)
CONSOLIDATION_CANDLES = 2   # 盘整K线数量 (30分钟 = 2 * 15m)
PULLBACK_RATIO = 0.5        # 回调不破比例 (0.5 = 实体中点)
OBSERVATION_WINDOW = 96     # 观察窗口：入场后观察多少根K线 (96*15m = 24小时)

DATA_DIR = "data"           # 数据目录
RESULTS_FILE = "stats_surge_distribution.csv"

# -----------------------------------------------------------------------------
# 统计逻辑
# -----------------------------------------------------------------------------
def analyze_file(filepath):
    try:
        df = pd.read_csv(filepath)
        if df.empty or len(df) < 50:
            return []
        
        # 确保按时间排序
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp').reset_index(drop=True)
        
        stats = []
        i = 0
        n = len(df)
        
        while i < n - CONSOLIDATION_CANDLES - OBSERVATION_WINDOW:
            # 1. 识别大阳线 (Surge Candle at i)
            open_price = df.loc[i, 'open']
            close_price = df.loc[i, 'close']
            
            if open_price == 0:
                i += 1
                continue
                
            surge_pct = (close_price - open_price) / open_price
            
            if surge_pct > SURGE_THRESHOLD:
                # 2. 检查后续盘整
                surge_midpoint = open_price + (close_price - open_price) * (1 - PULLBACK_RATIO)
                is_valid_setup = True
                for j in range(1, CONSOLIDATION_CANDLES + 1):
                    if i + j >= n:
                        is_valid_setup = False
                        break
                    if df.loc[i+j, 'low'] < surge_midpoint:
                        is_valid_setup = False
                        break
                
                if is_valid_setup:
                    # 3. 入场点
                    entry_idx = i + CONSOLIDATION_CANDLES + 1
                    entry_price = df.loc[entry_idx, 'open']
                    
                    # 4. 统计入场后的分布 (MAE/MFE)
                    # MFE (Maximum Favorable Excursion): 最大潜在收益 (最高价 - 入场价)
                    # MAE (Maximum Adverse Excursion): 最大潜在亏损 (入场价 - 最低价)
                    
                    # 我们观察未来 OBSERVATION_WINDOW 根K线内的极值
                    window_end = min(n, entry_idx + OBSERVATION_WINDOW)
                    future_window = df.iloc[entry_idx:window_end]
                    
                    if future_window.empty:
                        i += 1
                        continue

                    # 相对入场价的最高价和最低价
                    max_price = future_window['high'].max()
                    min_price = future_window['low'].min()
                    
                    # 计算百分比
                    mfe_pct = (max_price - entry_price) / entry_price
                    mae_pct = (min_price - entry_price) / entry_price # 负数
                    
                    # 记录第一次触及各阈值的时间（K线数）
                    # 例如：多久能涨5%？多久会跌5%？
                    
                    stats.append({
                        'symbol': os.path.basename(filepath).replace('.csv', ''),
                        'entry_time': df.loc[entry_idx, 'timestamp'],
                        'entry_price': entry_price,
                        'surge_pct': surge_pct,
                        'mfe_24h': mfe_pct,  # 24小时内最大涨幅
                        'mae_24h': mae_pct,  # 24小时内最大跌幅
                        # 记录一些离散分布点，方便画直方图
                        'hit_tp_5': 1 if mfe_pct >= 0.05 else 0,
                        'hit_tp_10': 1 if mfe_pct >= 0.10 else 0,
                        'hit_tp_20': 1 if mfe_pct >= 0.20 else 0,
                        'hit_tp_50': 1 if mfe_pct >= 0.50 else 0,
                        'hit_sl_5': 1 if mae_pct <= -0.05 else 0,
                        'hit_sl_10': 1 if mae_pct <= -0.10 else 0,
                        # 盈亏比分布：如果我们在它跌破 -7% 之前，它最高涨到了多少？
                        # 这需要逐根扫描
                    })
                    
                    # 细化：计算在触及 -7% 止损之前的最大涨幅 (Realized MFE before Stop)
                    stop_loss_price = entry_price * 0.93
                    realized_max_price = entry_price
                    stopped_out = False
                    
                    for k in range(entry_idx, window_end):
                        curr_low = df.loc[k, 'low']
                        curr_high = df.loc[k, 'high']
                        
                        if curr_low <= stop_loss_price:
                            stopped_out = True
                            # 记录止损前的最高价
                            # 注意：如果同一根K线既创新高又止损，这里假设先冲高再回落(保守估计)
                            # 或者保守估计：如果 curr_low 触及止损，则该K线的 high 不算数？
                            # 通常假设随机。这里记录止损发生时的状态。
                            break
                        
                        if curr_high > realized_max_price:
                            realized_max_price = curr_high
                            
                    stats[-1]['max_gain_before_sl_7pct'] = (realized_max_price - entry_price) / entry_price
                    stats[-1]['stopped_out_7pct'] = 1 if stopped_out else 0

                    # 避免重叠
                    i += 1
                else:
                    i += 1
            else:
                i += 1
                
        return stats

    except Exception as e:
        print(f"Error processing {filepath}: {e}")
        return []

# -----------------------------------------------------------------------------
# 主程序
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    all_stats = []
    
    if os.path.exists(DATA_DIR):
        files = [f for f in os.listdir(DATA_DIR) if f.endswith(".csv")]
        print(f"Found {len(files)} files. Starting analysis...")
        
        for idx, f in enumerate(files):
            if idx % 50 == 0:
                print(f"Processing {idx}/{len(files)}...")
            filepath = os.path.join(DATA_DIR, f)
            stats = analyze_file(filepath)
            all_stats.extend(stats)
            
    else:
        print(f"Data directory {DATA_DIR} not found.")

    if all_stats:
        df = pd.DataFrame(all_stats)
        df.to_csv(RESULTS_FILE, index=False)
        print(f"Analysis complete. Saved {len(df)} entries to {RESULTS_FILE}")
        
        # 打印简要分布
        print("\n=== Distribution Summary ===")
        print(f"Total Entries: {len(df)}")
        print(f"Avg Max Gain (24h): {df['mfe_24h'].mean()*100:.2f}%")
        print(f"Avg Max Loss (24h): {df['mae_24h'].mean()*100:.2f}%")
        print("\n--- Probability of Reaching Targets (within 24h) ---")
        print(f"Hit +5%: {(df['hit_tp_5'].mean()*100):.1f}%")
        print(f"Hit +10%: {(df['hit_tp_10'].mean()*100):.1f}%")
        print(f"Hit +20%: {(df['hit_tp_20'].mean()*100):.1f}%")
        print(f"Hit +50%: {(df['hit_tp_50'].mean()*100):.1f}%")
        print("\n--- Risk Metrics ---")
        print(f"Hit -5%: {(df['hit_sl_5'].mean()*100):.1f}%")
        print(f"Hit -10%: {(df['hit_sl_10'].mean()*100):.1f}%")
        
        print("\n--- If Stop Loss = -7% ---")
        stopped_mask = df['stopped_out_7pct'] == 1
        print(f"Stop Loss Triggered Rate: {stopped_mask.mean()*100:.1f}%")
        print(f"Avg Max Gain (Before Stop): {df['max_gain_before_sl_7pct'].mean()*100:.2f}%")
        
    else:
        print("No entries found.")
