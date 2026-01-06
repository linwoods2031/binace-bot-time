import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

def run_leverage_test():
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
    
    # Sort by time is CRITICAL for simulation
    df = df.sort_values('entry_time').reset_index(drop=True)
    
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    if len(filtered_df) == 0:
        print("No trades in Golden Window.")
        return

    print(f"Simulating Leverage on {len(filtered_df)} trades (Golden Window 04:00-08:00 UTC+8)...")
    
    # 2. Define Scenarios
    # Scenario A: Spot-like (1000u Principal, 1x Leverage, Position = 1000u)
    # Scenario B: Futures (200u Principal, 5x Leverage, Position = 1000u)
    # Scenario C: Futures Compounding (200u Principal, 5x Leverage, Position = Balance * 5)
    
    scenarios = [
        {
            "name": "Spot (1k, 1x)", 
            "initial_capital": 1000.0, 
            "leverage": 1.0, 
            "mode": "fixed_position", 
            "position_size": 1000.0
        },
        {
            "name": "Futures (200u, 5x)", 
            "initial_capital": 200.0, 
            "leverage": 5.0, 
            "mode": "fixed_position", 
            "position_size": 1000.0 # 200 * 5
        },
        {
            "name": "Spot Compound 10%", 
            "initial_capital": 1000.0, 
            "leverage": 1.0, 
            "mode": "percent_equity", 
            "percent": 0.10 # Position = 10% of 1000 = 100
        },
        {
            "name": "Futures Compound 10%", 
            "initial_capital": 200.0, 
            "leverage": 5.0, 
            "mode": "percent_equity", 
            "percent": 0.10 # Position = 10% of 200 * 5 = 100 (Same exposure, less capital)
        },
        {
            "name": "Futures Full Kelly (5x)",
             "initial_capital": 200.0,
             "leverage": 5.0,
             "mode": "percent_equity",
             "percent": 1.0 # Uses 100% of Margin * 5x = 500% exposure relative to equity
        }
    ]
    
    print("\n" + "="*100)
    print(f"{'Scenario':<25} | {'Start':<8} | {'Final Balance':<15} | {'Return %':<10} | {'Max DD %':<10} | {'Min Bal':<10}")
    print("-" * 100)
    
    for scen in scenarios:
        balance = scen['initial_capital']
        peak_balance = balance
        max_drawdown = 0.0
        min_balance = balance
        
        is_bust = False
        
        for _, row in filtered_df.iterrows():
            pnl_pct = row['pnl'] # Raw price change %
            
            # Determine Position Size (Notional Value)
            if scen['mode'] == 'fixed_position':
                pos_size = scen['position_size']
            else:
                # Percent of Equity -> Scaled by Leverage
                # Example: 200u Balance, 10% Risk, 5x Lev
                # Margin Used = 200 * 0.10 = 20u
                # Position Size = 20u * 5 = 100u
                margin_to_use = balance * scen['percent']
                pos_size = margin_to_use * scen['leverage']
            
            # Check if we have enough margin to open this position
            required_margin = pos_size / scen['leverage']
            if required_margin > balance:
                # Reduce position to max available
                pos_size = balance * scen['leverage']
            
            # Calculate Profit/Loss ($)
            # PnL = Notional Position * Price Change %
            profit = pos_size * pnl_pct
            
            balance += profit
            
            # Update Stats
            if balance > peak_balance:
                peak_balance = balance
            
            dd = (peak_balance - balance) / peak_balance if peak_balance > 0 else 0
            if dd > max_drawdown:
                max_drawdown = dd
                
            if balance < min_balance:
                min_balance = balance
            
            # Liquidation Check (Simplified)
            # If Balance <= 0, game over
            if balance <= 0.1:
                balance = 0
                is_bust = True
                break
        
        total_return = (balance - scen['initial_capital']) / scen['initial_capital'] if scen['initial_capital'] > 0 else 0
        
        bust_str = " (BUST)" if is_bust else ""
        print(f"{scen['name']:<25} | ${scen['initial_capital']:<7.0f} | ${balance:,.2f}{bust_str:<7} | {total_return*100:,.1f}%{'':<4} | {max_drawdown*100:.1f}%{'':<5} | ${min_balance:,.2f}")

    print("="*100)
    print("\nAnalysis:")
    print("1. 'Spot (1k, 1x)' vs 'Futures (200u, 5x)' compares using 1000u cash vs 200u margin for same 1000u position.")
    print("   They should have similar absolute dollar profits, but Futures has higher ROE and Drawdown.")
    print("2. Drawdown % is relative to the STARTING capital (or peak equity).")

if __name__ == "__main__":
    run_leverage_test()
