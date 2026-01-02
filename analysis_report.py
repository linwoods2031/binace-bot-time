import pandas as pd
import numpy as np
import sys
import os

# Add current directory to path to import modules
sys.path.append(os.getcwd())

from modules.stats_analyzer import StatsAnalyzer

def print_ascii_bar(label, value, max_value, width=50):
    """Print an ASCII bar chart"""
    bar_len = int((value / max_value) * width) if max_value > 0 else 0
    bar = "█" * bar_len
    print(f"{label:<20} | {bar:<{width}} {value}")

def main():
    file_path = "results_trends.csv"
    if not os.path.exists(file_path):
        print(f"Error: {file_path} not found.")
        return

    print(f"Loading data from {file_path}...")
    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        print(f"Error reading CSV: {e}")
        return

    if df.empty:
        print("Data is empty.")
        return

    total_trends = len(df)
    print(f"\nTotal Trends Analyzed: {total_trends}")
    
    # Filter for meaningful gains (e.g., > 5%) to reduce noise from tiny fluctuations
    # The bot config might have already filtered this, but let's see.
    # Assuming the bot collected trends > min_trend_gain_pct (10% in config)
    
    analyzer = StatsAnalyzer()
    
    # 1. Check Clusters (30%, 50%, 100%)
    print("\n" + "="*60)
    print("TARGET THRESHOLD ANALYSIS (Tolerance ±5%)")
    print("="*60)
    targets = [0.30, 0.50, 1.00]
    clusters = analyzer.check_clusters(df, targets=targets, tolerance=0.05)
    
    for target, data in clusters.items():
        pct_str = f"{target*100:.0f}%"
        count = data['count']
        ratio = data['percentage'] * 100
        print(f"Target {pct_str:<10}: {count:>5} trends ({ratio:>5.2f}%)")

    # 2. General Distribution
    print("\n" + "="*60)
    print("GAIN DISTRIBUTION (Bin size: 2%)")
    print("="*60)
    
    # Custom bins: finer resolution up to 100%
    bins = [i/100 for i in range(10, 102, 2)] # 0.10, 0.12, ... 1.00
    labels = [f"{int(b*100)}-{int((b+0.02)*100)}%" for b in bins[:-1]]
    
    # Use pandas cut
    df['gain_bin'] = pd.cut(df['gain_pct'], bins=bins, labels=labels, right=False)
    dist = df['gain_bin'].value_counts().sort_index()
    
    max_count = dist.max()
    for label, count in dist.items():
        print_ascii_bar(str(label), count, max_count)

    # 3. Detailed Statistics
    print("\n" + "="*60)
    print("STATISTICS SUMMARY")
    print("="*60)
    print(df['gain_pct'].describe())
    
    # 4. Top Gainers
    print("\n" + "="*60)
    print("TOP 10 GAINERS")
    print("="*60)
    top_10 = df.sort_values('gain_pct', ascending=False).head(10)
    for _, row in top_10.iterrows():
        print(f"{row['symbol']:<15} {row['start_time'][:10]} -> {row['end_time'][:10]} : +{row['gain_pct']*100:.1f}% ({row['duration_candles']} candles)")

if __name__ == "__main__":
    main()
