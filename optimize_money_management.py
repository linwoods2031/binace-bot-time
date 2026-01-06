import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta
import itertools

RESULTS_FILE = "results_all_markets.csv"

class Simulator:
    def __init__(self, df, total_capital=1000.0, alloc_per_life=200.0, leverage=5.0):
        self.trades = df
        self.initial_capital = total_capital
        self.alloc = alloc_per_life
        self.lev = leverage
        self.max_lives = int(total_capital // alloc_per_life)

    def run(self, strategy_name, params):
        master_bal = self.initial_capital
        sub_bal = 0.0
        lives_used = 0
        consecutive_wins = 0
        total_withdrawals = 0.0
        
        # Initial Load
        master_bal -= self.alloc
        sub_bal = self.alloc
        lives_used = 1
        
        is_bust = False
        
        for _, row in self.trades.iterrows():
            if sub_bal <= 1.0: # Bust check before trade
                if master_bal >= self.alloc:
                    master_bal -= self.alloc
                    sub_bal = self.alloc
                    lives_used += 1
                    consecutive_wins = 0
                else:
                    is_bust = True
                    break
            
            # Execute Trade
            pnl_pct = row['pnl']
            position = sub_bal * self.lev
            profit = position * pnl_pct
            sub_bal += profit
            
            # Win/Loss Streak
            if profit > 0:
                consecutive_wins += 1
            else:
                consecutive_wins = 0
            
            # --- Strategy Logic ---
            to_withdraw = 0.0
            
            if strategy_name == 'threshold':
                # Param 0: Threshold Multiplier (e.g. 2.0x Alloc)
                # Param 1: Withdraw Pct (e.g. 0.5 of Balance)
                thresh_mult = params[0]
                wd_pct = params[1]
                
                if sub_bal >= thresh_mult * self.alloc:
                    if wd_pct == 'reset':
                        # Withdraw everything above alloc
                        to_withdraw = sub_bal - self.alloc
                        sub_bal = self.alloc
                    else:
                        to_withdraw = sub_bal * wd_pct
                        sub_bal -= to_withdraw
                        
            elif strategy_name == 'streak':
                # Param 0: Win Streak Count (e.g. 3)
                # Param 1: Withdraw Pct (e.g. 0.5)
                streak_target = params[0]
                wd_pct = params[1]
                
                if consecutive_wins >= streak_target:
                    to_withdraw = sub_bal * wd_pct
                    sub_bal -= to_withdraw
                    consecutive_wins = 0 # Reset streak? Or keep counting? Usually reset logic is safer/clearer
            
            if to_withdraw > 0:
                master_bal += to_withdraw
                total_withdrawals += to_withdraw
        
        final_equity = master_bal + sub_bal
        return {
            'final_equity': final_equity,
            'lives_used': lives_used,
            'is_alive': not is_bust,
            'withdrawals': total_withdrawals
        }

def analyze_strategies():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    # Filter Golden Window
    df['dt_utc'] = pd.to_datetime(df['entry_time'], unit='ms', utc=True)
    tz_shanghai = timezone(timedelta(hours=8))
    df['dt_utc8'] = df['dt_utc'].dt.tz_convert(tz_shanghai)
    df['hour'] = df['dt_utc8'].dt.hour
    df = df.sort_values('entry_time').reset_index(drop=True)
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    if len(filtered_df) == 0:
        print("No trades in Golden Window.")
        return

    sim = Simulator(filtered_df)
    
    print(f"Optimizing on {len(filtered_df)} trades (Golden Window 04:00-08:00 UTC+8)")
    print("Base: 1000u Total, 5 Lives (200u each), 5x Leverage")
    
    # --- Strategy Grid Search: Threshold (2x-5x) vs Withdraw % (30%-70%) ---
    print("\n=== Grid Search Heatmap: Multiplier vs Withdraw % ===")
    print("Values shown are Final Equity in 'k' (Thousands). Start = 1k.")
    
    multipliers = [2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
    withdraw_pcts = [0.3, 0.4, 0.5, 0.6, 0.7]
    
    # Header
    header = f"{'Mult \\ Pct':<12} | " + " | ".join([f"{p*100:.0f}%".center(8) for p in withdraw_pcts])
    print("-" * len(header))
    print(header)
    print("-" * len(header))
    
    for mult in multipliers:
        row_str = f"{mult}x{'':<8} | "
        for pct in withdraw_pcts:
            res = sim.run('threshold', [mult, pct])
            # Format: Final Equity (K)
            eq_k = res['final_equity'] / 1000.0 
            
            # Simple formatting for readability
            if eq_k > 1000:
                val_str = f"{eq_k/1000:.1f}M"
            elif eq_k > 0:
                val_str = f"{eq_k:.1f}k"
            else:
                val_str = "BUST"
                
            row_str += f"{val_str.center(8)} | "
        print(row_str)
    
    print("-" * len(header))
    print("Note: '38.8k' means $38,800. '1.5M' means $1,500,000.")

if __name__ == "__main__":
    analyze_strategies()
