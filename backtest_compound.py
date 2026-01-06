import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

def run_compound_test():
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
    
    # Sort by time is CRITICAL for compounding simulation
    df = df.sort_values('entry_time').reset_index(drop=True)
    
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    if len(filtered_df) == 0:
        print("No trades in Golden Window.")
        return

    print(f"Simulating Compounding on {len(filtered_df)} trades (Golden Window 04:00-08:00 UTC+8)...")
    
    # 2. Define Scenarios
    initial_capital = 1000.0
    scenarios = [
        {"name": "Fixed 100u", "type": "fixed", "amount": 100.0},
        {"name": "Compound 10%", "type": "pct", "amount": 0.10},
        {"name": "Compound 20%", "type": "pct", "amount": 0.20},
        {"name": "Compound 30%", "type": "pct", "amount": 0.30},
        {"name": "Compound 50%", "type": "pct", "amount": 0.50},
        {"name": "Kelly (Full)", "type": "pct", "amount": 0.99} # Theoretical extreme
    ]
    
    print("\n" + "="*80)
    print(f"{'Scenario':<20} | {'Final Balance':<15} | {'Return %':<10} | {'Max DD %':<10} | {'Min Balance':<12}")
    print("-" * 80)
    
    for scen in scenarios:
        balance = initial_capital
        peak_balance = initial_capital
        max_drawdown = 0.0
        min_balance = initial_capital
        
        equity_curve = [balance]
        
        for _, row in filtered_df.iterrows():
            pnl_pct = row['pnl']
            
            # Determine Position Size
            if scen['type'] == 'fixed':
                pos_size = scen['amount']
            else:
                pos_size = balance * scen['amount']
            
            # Ensure we can't bet more than we have (bankruptcy check)
            if pos_size > balance:
                pos_size = balance
            
            # Calculate Profit/Loss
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
            
            equity_curve.append(balance)
            
            # If bust, stop
            if balance <= 1: # Effectively zero
                break
        
        total_return = (balance - initial_capital) / initial_capital
        
        print(f"{scen['name']:<20} | ${balance:,.2f}{'':<5} | {total_return*100:,.1f}%{'':<4} | {max_drawdown*100:.1f}%{'':<5} | ${min_balance:,.2f}")

    print("="*80)
    print("\nNote: 'Compound X%' means using X% of current account equity for each trade.")
    print("      Simulation assumes sequential trades (profits reinvested immediately).")

if __name__ == "__main__":
    run_compound_test()
