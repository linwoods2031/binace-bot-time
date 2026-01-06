I will rewrite the `README.md` file to provide a comprehensive technical documentation of the project, focusing on the three requested areas: **Framework**, **Strategy**, and **Logic**.

The new documentation will cover:

1. **Framework Architecture**:

   * **Data Layer**: How `DataLoader` handles Binance API, pagination, and caching.

   * **Analysis Layer**: How `TrendAnalyzer` and `StatsAnalyzer` process raw data.

   * **Backtest Layer**: How the strategy engine utilizes historical trends.

   * **Reporting Layer**: The role of `analysis_report.py`.

2. **Algorithmic Logic (Deep Dive)**:

   * **Trend Identification Algorithm**: A step-by-step explanation of the "Unbroken Trend" logic (High/Low tracking, Pullback calculation, Breakout confirmation).

   * **Statistical Clustering**: How the system verifies psychological target levels (30%, 50%, 100%).

3. **Strategy Details**:

   * **Entry Signals**: Logic for entering trades based on trend maturity thresholds (30%/50%/100%) and Volume Multipliers.

   * **Risk Management**: Explanation of the fixed TP/SL (Take Profit/Stop Loss) mechanisms used in the backtest.

4. **Usage Guide**: Updated instructions for running the analysis, reporting, and backtesting modules.

