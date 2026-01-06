import pandas as pd
import numpy as np
# import matplotlib.pyplot as plt

RESULTS_FILE = "results_all_markets.csv"

def analyze():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    print(f"Loaded {len(df)} trades from {RESULTS_FILE}")

    # 1. Overall Stats
    win_rate = (df['pnl'] > 0).mean()
    avg_pnl = df['pnl'].mean()
    total_pnl = df['pnl'].sum()
    
    print("\n=== Overall Performance ===")
    print(f"Total Trades: {len(df)}")
    print(f"Win Rate: {win_rate*100:.2f}%")
    print(f"Avg PnL per Trade: {avg_pnl*100:.2f}%")
    print(f"Total PnL (uncompounded): {total_pnl*100:.2f}%")
    
    # 2. Stats by Symbol (Top 20)
    print("\n=== Top Performing Symbols (by Avg PnL, min 2 trades) ===")
    symbol_stats = df.groupby('symbol').agg({
        'pnl': ['count', 'mean', 'sum'],
        'fill_rate': 'mean'
    })
    symbol_stats.columns = ['count', 'avg_pnl', 'total_pnl', 'avg_fill']
    # Filter for symbols with at least 2 trades to avoid noise
    valid_stats = symbol_stats[symbol_stats['count'] >= 2]
    top_symbols = valid_stats.sort_values('avg_pnl', ascending=False).head(20)
    print(top_symbols)

    # 3. Stats by Symbol (Most Active)
    print("\n=== Most Active Symbols ===")
    active_symbols = symbol_stats.sort_values('count', ascending=False).head(20)
    print(active_symbols)

    # 4. Monthly/Weekly Distribution (Optional, if timestamp is parsable)
    # df['date'] = pd.to_datetime(df['entry_time'], unit='ms')
    
    # 5. Save Summary
    summary_file = "analysis_summary.txt"
    with open(summary_file, "w") as f:
        f.write(f"Total Trades: {len(df)}\n")
        f.write(f"Win Rate: {win_rate*100:.2f}%\n")
        f.write(f"Avg PnL: {avg_pnl*100:.2f}%\n")
        f.write("\nTop Symbols:\n")
        f.write(top_symbols.to_string())

if __name__ == "__main__":
    analyze()
