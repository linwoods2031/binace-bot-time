import pandas as pd
import numpy as np
import os
import glob
from itertools import product
from datetime import datetime
import json

# 配置
DATA_DIR = "data"
TRENDS_FILE = "results_trends.csv"
OUTPUT_FILE = "strategy_long_100_comparison.csv"

# 参数网格
TP_RATIOS = [0.10, 0.20, 0.50, 1.00] # 追多策略，止盈可以放大：10%, 20%, 50%, 100%
SL_RATIOS = [0.05, 0.10, 0.20] # 止损：5%, 10%, 20%
ENTRY_THRESHOLDS = [1.00] # 只测 100% 涨幅
VOL_MULTIPLIERS = [0, 2.0, 3.0, 5.0] 
DIRECTION = 'LONG' # 明确方向：做多

def load_data(symbol):
    """加载单个币种的 CSV 数据"""
    # ... (保持不变)
    # 简单的文件名清理
    safe_symbol = symbol.replace('/', '_').replace(':', '_')
    path = os.path.join(DATA_DIR, f"{safe_symbol}.csv")
    
    if not os.path.exists(path):
        # 尝试模糊匹配
        candidates = glob.glob(os.path.join(DATA_DIR, f"*{safe_symbol.split('_')[0]}*.csv"))
        if candidates:
            path = candidates[0]
        else:
            return None

    try:
        df = pd.read_csv(path)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # 计算成交量均线 (用于判断放量)
        df['vol_ma'] = df['volume'].rolling(window=20).mean()
        
        return df
    except Exception as e:
        return None

def run_backtest():
    print(f"Loading trends from {TRENDS_FILE}...")
    try:
        trends = pd.read_csv(TRENDS_FILE)
    except Exception as e:
        print(f"Failed to read trends file: {e}")
        return

    min_threshold = min(ENTRY_THRESHOLDS)
    targets = trends[trends['gain_pct'] >= min_threshold].copy()
    print(f"Found {len(targets)} trends reaching minimum {min_threshold*100}% gain.")
    
    if targets.empty:
        print("No trends found matching criteria.")
        return

    # 准备结果容器
    # 增加 entry_threshold, vol_mult 维度
    results_stats = {
        (entry_thresh, vol_mult, tp, sl): {'wins': 0, 'losses': 0, 'net_pnl': 0.0, 'trades': 0} 
        for entry_thresh, vol_mult, tp, sl in product(ENTRY_THRESHOLDS, VOL_MULTIPLIERS, TP_RATIOS, SL_RATIOS)
    }

    grouped = targets.groupby('symbol')
    
    processed_count = 0
    total_symbols = len(grouped)

    for symbol, group in grouped:
        processed_count += 1
        if processed_count % 50 == 0:
            print(f"Processing {processed_count}/{total_symbols} symbols...")
            
        df = load_data(symbol)
        if df is None or df.empty:
            continue
            
        df = df.sort_values('timestamp').reset_index(drop=True)
        
        for _, trend in group.iterrows():
            start_time = pd.to_datetime(trend['start_time'])
            trend_data = df[df['timestamp'] >= start_time]
            
            if trend_data.empty:
                continue
                
            start_price = trend['start_price']
            
            # 对每个 entry_threshold 分别处理
            for entry_threshold in ENTRY_THRESHOLDS:
                # 如果该趋势涨幅不够这个阈值，直接跳过
                if trend['gain_pct'] < entry_threshold:
                    continue
                    
                entry_trigger_price = start_price * (1 + entry_threshold)
                
                # 对每个放量倍数分别寻找切入点
                for vol_mult in VOL_MULTIPLIERS:
                    trigger_idx = -1
                    entry_price = 0.0
                    
                    # 寻找该倍数下的触发点
                    for idx, row in trend_data.iterrows():
                        # 价格条件
                        price_condition = row['high'] >= entry_trigger_price
                        
                        # 放量条件
                        if vol_mult > 0:
                            vol_ma = row['vol_ma']
                            if pd.isna(vol_ma) or vol_ma == 0:
                                continue
                            vol_condition = row['volume'] >= vol_ma * vol_mult
                        else:
                            vol_condition = True
                        
                        if price_condition and vol_condition:
                            trigger_idx = idx
                            entry_price = row['close']
                            break
                    
                    if trigger_idx == -1:
                        continue

                    # 模拟交易
                    sim_data = df.loc[trigger_idx+1:]
                    if sim_data.empty:
                        continue
                    
                    # 对该组合下的所有 TP/SL 组合进行结算
                    for tp_pct in TP_RATIOS:
                        for sl_pct in SL_RATIOS:
                            if DIRECTION == 'LONG':
                                target_sl_price = entry_price * (1 - sl_pct)
                                target_tp_price = entry_price * (1 + tp_pct)
                            else: # SHORT
                                target_sl_price = entry_price * (1 + sl_pct)
                                target_tp_price = entry_price * (1 - tp_pct)
                            
                            outcome = None
                            pnl = 0.0
                            
                            for _, row in sim_data.iterrows():
                                current_high = row['high']
                                current_low = row['low']
                                
                                if DIRECTION == 'LONG':
                                    hit_tp = current_high >= target_tp_price
                                    hit_sl = current_low <= target_sl_price
                                else: # SHORT
                                    hit_sl = current_high >= target_sl_price
                                    hit_tp = current_low <= target_tp_price
                                
                                if hit_sl:
                                    outcome = 'loss'
                                    pnl = -sl_pct
                                    break
                                elif hit_tp:
                                    outcome = 'win'
                                    pnl = tp_pct
                                    break
                            
                            if outcome is None:
                                last_close = sim_data.iloc[-1]['close']
                                if DIRECTION == 'LONG':
                                    pnl = (last_close - entry_price) / entry_price
                                else:
                                    pnl = (entry_price - last_close) / entry_price
                                outcome = 'win' if pnl > 0 else 'loss'
                            
                            stats = results_stats[(entry_threshold, vol_mult, tp_pct, sl_pct)]
                            stats['trades'] += 1
                            stats['net_pnl'] += pnl
                            if outcome == 'win':
                                stats['wins'] += 1
                            else:
                                stats['losses'] += 1

    # 生成报告
    report_data = []
    for (entry, vol, tp, sl), stats in results_stats.items():
        total = stats['trades']
        if total == 0:
            continue
        win_rate = stats['wins'] / total
        avg_pnl = stats['net_pnl'] / total
        
        report_data.append({
            'Entry_Threshold': entry,
            'Vol_Mult': vol,
            'TP_Pct': tp,
            'SL_Pct': sl,
            'Win_Rate': win_rate,
            'Avg_PnL': avg_pnl,
            'Trades': total,
            'Total_PnL': stats['net_pnl']
        })
    
    report_df = pd.DataFrame(report_data)
    # 按阈值和放量倍数排序
    report_df = report_df.sort_values(['Entry_Threshold', 'Vol_Mult', 'Total_PnL'], ascending=[True, True, False])
    
    print("\nBacktest Complete.")
    print(report_df.to_string())
    report_df.to_csv(OUTPUT_FILE, index=False)

if __name__ == "__main__":
    run_backtest()
