import pandas as pd
import numpy as np
import os
import sys

# -----------------------------------------------------------------------------
# 策略逻辑：大阳线回调网格挂单 (Limit Grid Entry)
# -----------------------------------------------------------------------------
# 核心思想：
# 1. 识别大阳线 (Surge > 7%)
# 2. 不追高，而是在大阳线实体的 [0.382, 0.5, 0.618] 回撤位挂单。
# 3. 分批建仓：例如 30% @ 0.382, 30% @ 0.5, 40% @ 0.618
# 4. 统一止损：大阳线底部 (Open Price) 下方一点点。
# 5. 统一止盈：大阳线顶部 (Close Price) 上方，或者 1:2 盈亏比。

# 参数配置
SURGE_THRESHOLD = 0.07      # 7%
GRID_LEVELS = [0.382, 0.5, 0.618] # 斐波那契回撤位 (相对于 Surge Open -> Close)
GRID_WEIGHTS = [0.3, 0.3, 0.4]    # 仓位分配
STOP_LOSS_BUFFER = 0.01     # 止损放在 Open - 1%
TAKE_PROFIT_RATIO = 1.5     # 盈亏比 1.5 (相对于平均持仓成本)

DATA_DIR = "data_fresh"
RESULTS_FILE = "results_all_markets.csv"

def run_backtest_file(filepath):
    try:
        df = pd.read_csv(filepath)
        if df.empty or len(df) < 50:
            return []
        
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp').reset_index(drop=True)
            
        trades = []
        i = 0
        n = len(df)
        
        while i < n - 5: # 只要后面还有几根K线就可以
            # 1. 识别信号
            open_p = df.loc[i, 'open']
            close_p = df.loc[i, 'close']
            
            if open_p == 0: 
                i+=1
                continue
                
            surge_pct = (close_p - open_p) / open_p
            
            if surge_pct > SURGE_THRESHOLD:
                # print(f"DEBUG: Surge detected {os.path.basename(filepath)} at {i}: {surge_pct:.4f}")
                # 定义网格挂单
                # 价格从 Close 回落到 Open。
                # Level 0.382 意味着价格回撤了涨幅的 38.2%
                # Price = Close - (Close - Open) * Level
                surge_amp = close_p - open_p
                entry_orders = []
                for level, weight in zip(GRID_LEVELS, GRID_WEIGHTS):
                    price = close_p - (surge_amp * level)
                    entry_orders.append({'price': price, 'weight': weight, 'filled': False})
                
                stop_loss_price = open_p * (1 - STOP_LOSS_BUFFER)
                
                # 2. 模拟挂单成交 (在未来 24小时内 = 96根K线)
                # 假设挂单有效期 24小时，如果不成交就撤单
                
                filled_amount = 0.0
                total_cost = 0.0
                avg_price = 0.0
                
                position_active = False
                entry_time = None
                
                # 止损触发标志
                sl_triggered = False
                
                # 观察窗口
                window_end = min(n, i + 96)
                
                # 从 i+1 开始遍历
                for k in range(i + 1, window_end):
                    curr_low = df.loc[k, 'low']
                    curr_high = df.loc[k, 'high']
                    curr_time = df.loc[k, 'timestamp']
                    
                    # A. 检查止损 (如果已有仓位)
                    if position_active:
                        if curr_low <= stop_loss_price:
                            # 全部止损
                            exit_price = stop_loss_price
                            if df.loc[k, 'open'] < stop_loss_price:
                                exit_price = df.loc[k, 'open'] # 跳空止损
                            
                            pnl = (exit_price - avg_price) / avg_price
                            trades.append({
                                'symbol': os.path.basename(filepath),
                                'type': 'Grid',
                                'entry_time': entry_time,
                                'avg_entry': avg_price,
                                'exit_time': curr_time,
                                'exit_price': exit_price,
                                'pnl': pnl,
                                'fill_rate': filled_amount, # 仓位有多重
                                'status': 'SL'
                            })
                            sl_triggered = True
                            break
                        
                        # B. 检查止盈
                        # 动态计算目标：基于平均成本的 TP_RATIO
                        # Risk = AvgPrice - StopPrice
                        # Reward = Risk * TP_RATIO
                        # Target = AvgPrice + Reward
                        risk_per_token = avg_price - stop_loss_price
                        target_price = avg_price + (risk_per_token * TAKE_PROFIT_RATIO)
                        
                        if curr_high >= target_price:
                            # 止盈
                            pnl = (target_price - avg_price) / avg_price
                            trades.append({
                                'symbol': os.path.basename(filepath),
                                'type': 'Grid',
                                'entry_time': entry_time,
                                'avg_entry': avg_price,
                                'exit_time': curr_time,
                                'exit_price': target_price,
                                'pnl': pnl,
                                'fill_rate': filled_amount,
                                'status': 'TP'
                            })
                            sl_triggered = True # 借用标志结束循环
                            break
                    
                    # C. 检查挂单成交
                    # 如果当前 low 低于挂单价，则成交
                    # 注意：如果先跌破止损，则挂单成交后立即止损 (悲观假设)
                    # 这里简化：只要 Low < LimitPrice，就算成交
                    
                    new_fills = False
                    for order in entry_orders:
                        if not order['filled']:
                            if curr_low <= order['price']:
                                # 成交
                                order['filled'] = True
                                
                                # 更新持仓
                                current_val = total_cost * filled_amount # 旧的总价值
                                new_val = order['weight'] * order['price'] # 新买入价值(归一化)
                                # 这里 weight 是仓位比例。假设总资金 1.0
                                # Cost = Price
                                # Amount = Weight / Price
                                
                                # 简单加权平均价格计算
                                # AvgPrice = (OldPrice * OldWeight + NewPrice * NewWeight) / (OldWeight + NewWeight)
                                old_weight = filled_amount
                                new_weight = order['weight']
                                
                                avg_price = (avg_price * old_weight + order['price'] * new_weight) / (old_weight + new_weight)
                                filled_amount += new_weight
                                
                                if not position_active:
                                    position_active = True
                                    entry_time = curr_time
                                    
                                new_fills = True
                    
                    # 如果这一根K线直接打穿止损 (Low < SL)，而挂单在 SL 之上
                    # 那么会先成交，然后止损。
                    # 上面的逻辑是先 check SL。
                    # 如果 position_active 为 False，先成交，下一轮 check SL。
                    # 如果 position_active 为 True，先 check SL，再成交新单?
                    # 实际上：如果一根大阴线直接砸穿所有网格和止损。
                    # 结果应该是：所有单子全成交，然后全止损。
                    # 我们的逻辑：
                    # Loop 1: 成交第一网格。
                    # Loop 2: 发现 Low < SL，止损。
                    # 误差在于：可能同一根K线既成交了第二网格又止损了。
                    # 忽略微小误差。
                    
                # 循环结束，如果还有仓位没平
                if position_active and not sl_triggered:
                    # 期末平仓 (Time Stop)
                    curr_close = df.loc[min(n-1, i+96), 'close']
                    pnl = (curr_close - avg_price) / avg_price
                    trades.append({
                        'symbol': os.path.basename(filepath),
                        'type': 'Grid',
                        'entry_time': entry_time,
                        'avg_entry': avg_price,
                        'exit_time': df.loc[min(n-1, i+96), 'timestamp'],
                        'exit_price': curr_close,
                        'pnl': pnl,
                        'fill_rate': filled_amount,
                        'status': 'TimeExit'
                    })
                
                # 跳过这段时间，避免重复开仓
                i += 10 # 简单跳过
            else:
                i += 1
                
        return trades

    except Exception as e:
        print(f"Error processing {filepath}: {e}")
        return []

if __name__ == "__main__":
    all_trades = []
    if os.path.exists(DATA_DIR):
        files = [f for f in os.listdir(DATA_DIR) if f.endswith(".csv")]
        print(f"Testing Grid Strategy on {len(files)} files...")
        
        for idx, f in enumerate(files):
            if idx % 50 == 0: print(f"Processing {idx}...")
            trades = run_backtest_file(os.path.join(DATA_DIR, f))
            all_trades.extend(trades)
            
    if all_trades:
        df = pd.DataFrame(all_trades)
        print("\n=== Grid Strategy Results ===")
        print(f"Total Trades: {len(df)}")
        print(f"Win Rate: {(df['pnl'] > 0).mean()*100:.2f}%")
        print(f"Avg PnL: {df['pnl'].mean()*100:.2f}%")
        print(f"Avg Fill Rate: {df['fill_rate'].mean()*100:.1f}%")
        
        # 详细统计
        tp_trades = df[df['status'] == 'TP']
        sl_trades = df[df['status'] == 'SL']
        print(f"TP Count: {len(tp_trades)} | SL Count: {len(sl_trades)}")
        
        df.to_csv(RESULTS_FILE, index=False)
        print(f"Saved to {RESULTS_FILE}")
    else:
        print("No trades.")
