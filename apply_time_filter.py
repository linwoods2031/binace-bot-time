import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

def apply_filter():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    if len(df) == 0:
        print("No trades found.")
        return

    # Convert timestamp to UTC+8
    df['dt_utc'] = pd.to_datetime(df['entry_time'], unit='ms', utc=True)
    tz_shanghai = timezone(timedelta(hours=8))
    df['dt_utc8'] = df['dt_utc'].dt.tz_convert(tz_shanghai)
    df['hour'] = df['dt_utc8'].dt.hour

    # Define Filter: 04:00 <= hour < 08:00
    # Include 4, 5, 6, 7
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    # Original Stats
    orig_win_rate = (df['pnl'] > 0).mean()
    orig_avg_pnl = df['pnl'].mean()
    orig_total_pnl = df['pnl'].sum()
    
    # Filtered Stats
    new_win_rate = (filtered_df['pnl'] > 0).mean()
    new_avg_pnl = filtered_df['pnl'].mean()
    new_total_pnl = filtered_df['pnl'].sum()
    
    print("\n=== Impact of Time Filter (04:00 - 08:00 UTC+8) ===")
    print(f"{'Metric':<20} | {'Original':<15} | {'Filtered':<15} | {'Change':<10}")
    print("-" * 70)
    print(f"{'Trades Count':<20} | {len(df):<15} | {len(filtered_df):<15} | {-100*(1-len(filtered_df)/len(df)):.1f}%")
    print(f"{'Win Rate':<20} | {orig_win_rate*100:.2f}%{'':<9} | {new_win_rate*100:.2f}%{'':<9} | {new_win_rate*100 - orig_win_rate*100:+.2f}%")
    print(f"{'Avg PnL per Trade':<20} | {orig_avg_pnl*100:.2f}%{'':<9} | {new_avg_pnl*100:.2f}%{'':<9} | {new_avg_pnl*100 - orig_avg_pnl*100:+.2f}%")
    print(f"{'Total PnL':<20} | {orig_total_pnl*100:.2f}%{'':<9} | {new_total_pnl*100:.2f}%{'':<9} | {new_total_pnl*100 - orig_total_pnl*100:+.2f}%")
    
    print("\n=== Top Symbols in Golden Window ===")
    if not filtered_df.empty:
        symbol_stats = filtered_df.groupby('symbol').agg({
            'pnl': ['count', 'mean', 'sum'],
            'status': lambda x: (x == 'TP').mean()
        })
        symbol_stats.columns = ['trades', 'avg_pnl', 'total_pnl', 'win_rate']
        symbol_stats = symbol_stats.sort_values('total_pnl', ascending=False)
        print(symbol_stats.head(10).to_string())
    else:
        print("No trades in the filtered window.")

if __name__ == "__main__":
    apply_filter()
