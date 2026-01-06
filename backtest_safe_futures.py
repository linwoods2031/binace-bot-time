import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

def run_safe_futures_test():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    if len(df) == 0:
        print("No trades found.")
        return

    # 1. Filter Golden Window (04:00 - 08:00 UTC+8)
    df['dt_utc'] = pd.to_datetime(df['entry_time'], unit='ms', utc=True)
    tz_shanghai = timezone(timedelta(hours=8))
    df['dt_utc8'] = df['dt_utc'].dt.tz_convert(tz_shanghai)
    df['hour'] = df['dt_utc8'].dt.hour
    
    df = df.sort_values('entry_time').reset_index(drop=True)
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    if len(filtered_df) == 0:
        print("No trades in Golden Window.")
        return

    print(f"Testing Safe Parameters on {len(filtered_df)} trades (Golden Window)...")
    
    # 2. Define Scenarios based on Effective Leverage
    # Effective Leverage = (Position Size) / (Account Equity)
    # This is the single most important metric for risk.
    
    # Base Principal = 200u
    scenarios = [
        # Very Conservative
        {"name": "Safe (Eff Lev 0.6x)", "margin_pct": 0.30, "leverage": 2.0}, 
        # Conservative / Spot-like
        {"name": "Spot-Like (Eff Lev 0.9x)", "margin_pct": 0.30, "leverage": 3.0},
        # Moderate
        {"name": "Moderate (Eff Lev 1.0x)", "margin_pct": 0.50, "leverage": 2.0},
        # Aggressive (Recommended Max)
        {"name": "Aggressive (Eff Lev 1.5x)", "margin_pct": 0.50, "leverage": 3.0},
        # High Risk (Limit)
        {"name": "High Risk (Eff Lev 2.0x)", "margin_pct": 1.00, "leverage": 2.0},
        # Danger Zone
        {"name": "Danger (Eff Lev 3.0x)", "margin_pct": 1.00, "leverage": 3.0},
    ]
    
    print("\n" + "="*110)
    print(f"{'Scenario':<25} | {'Eff Lev':<8} | {'Final Balance':<15} | {'Return %':<10} | {'Max DD %':<10} | {'Risk of Ruin'}")
    print("-" * 110)
    
    for scen in scenarios:
        initial_capital = 200.0
        balance = initial_capital
        peak_balance = balance
        max_drawdown = 0.0
        
        eff_leverage = scen['margin_pct'] * scen['leverage']
        
        is_bust = False
        
        for _, row in filtered_df.iterrows():
            pnl_pct = row['pnl'] # Raw price change %
            
            # Position Size = Equity * Effective Leverage
            # e.g. 200 * 0.9 = 180u Position
            pos_size = balance * eff_leverage
            
            # Profit = Position * PnL
            profit = pos_size * pnl_pct
            
            balance += profit
            
            # Update Stats
            if balance > peak_balance:
                peak_balance = balance
            
            dd = (peak_balance - balance) / peak_balance if peak_balance > 0 else 0
            if dd > max_drawdown:
                max_drawdown = dd
            
            # Bankruptcy Check
            if balance < 10: # Less than min trade size
                is_bust = True
                balance = 0
                break
        
        total_return = (balance - initial_capital) / initial_capital
        
        bust_str = "YES (BUST)" if is_bust else "No"
        print(f"{scen['name']:<25} | {eff_leverage:<8.1f} | ${balance:,.2f}{'':<5} | {total_return*100:,.1f}%{'':<4} | {max_drawdown*100:.1f}%{'':<5} | {bust_str}")

    print("="*110)
    print("\nKey Takeaways:")
    print("1. 'Eff Lev' (Effective Leverage) = Position Size / Account Equity.")
    print("2. Safe Zone: Eff Lev <= 1.0x (Behaves like Spot, very hard to bust).")
    print("3. Growth Zone: Eff Lev 1.5x (Good balance of speed and risk).")
    print("4. Danger Zone: Eff Lev >= 2.0x (Risk of Ruin increases significantly).")

if __name__ == "__main__":
    run_safe_futures_test()
