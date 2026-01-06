import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

def analyze_time():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    if len(df) == 0:
        print("No trades found.")
        return

    print(f"Loaded {len(df)} trades for time analysis.")

    # Convert timestamp to UTC+8
    # Timestamp is likely in ms
    df['dt_utc'] = pd.to_datetime(df['entry_time'], unit='ms', utc=True)
    # Convert to UTC+8 (Beijing/Singapore Time)
    tz_shanghai = timezone(timedelta(hours=8))
    df['dt_utc8'] = df['dt_utc'].dt.tz_convert(tz_shanghai)
    
    df['hour'] = df['dt_utc8'].dt.hour
    
    # Define 4-hour sessions
    # 0-4, 4-8, 8-12, 12-16, 16-20, 20-24
    labels = ['00-04 (Late Night)', '04-08 (Early Morning)', '08-12 (Morning)', 
              '12-16 (Afternoon)', '16-20 (Evening)', '20-24 (Night)']
    df['session'] = pd.cut(df['hour'], bins=[0, 4, 8, 12, 16, 20, 24], labels=labels, right=False, include_lowest=True)

    # 1. Hourly Stats
    print("\n=== Hourly Performance (UTC+8) ===")
    hourly_stats = df.groupby('hour').agg({
        'pnl': ['count', 'mean', 'sum'],
        'status': lambda x: (x == 'TP').mean()
    })
    hourly_stats.columns = ['trades', 'avg_pnl', 'total_pnl', 'win_rate']
    hourly_stats['avg_pnl_pct'] = hourly_stats['avg_pnl'] * 100
    hourly_stats['win_rate_pct'] = hourly_stats['win_rate'] * 100
    
    # Sort by hour
    print(hourly_stats[['trades', 'win_rate_pct', 'avg_pnl_pct']].to_string(float_format="%.2f"))

    # 2. Best Hours
    print("\n=== Best Hours to Trade (by Avg PnL, min 5 trades) ===")
    valid_hours = hourly_stats[hourly_stats['trades'] >= 5]
    if not valid_hours.empty:
        print(valid_hours.sort_values('avg_pnl', ascending=False)[['trades', 'win_rate_pct', 'avg_pnl_pct']].head(5).to_string(float_format="%.2f"))
    else:
        print("Not enough data for 'Best Hours' (need >= 5 trades per hour)")

    # 3. Session Stats
    print("\n=== Session Performance (4-hour blocks) ===")
    session_stats = df.groupby('session', observed=False).agg({
        'pnl': ['count', 'mean', 'sum'],
        'status': lambda x: (x == 'TP').mean()
    })
    session_stats.columns = ['trades', 'avg_pnl', 'total_pnl', 'win_rate']
    session_stats['avg_pnl_pct'] = session_stats['avg_pnl'] * 100
    session_stats['win_rate_pct'] = session_stats['win_rate'] * 100
    
    print(session_stats[['trades', 'win_rate_pct', 'avg_pnl_pct']].to_string(float_format="%.2f"))

if __name__ == "__main__":
    analyze_time()
