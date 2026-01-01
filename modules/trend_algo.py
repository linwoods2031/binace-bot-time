import pandas as pd
import numpy as np

class TrendAnalyzer:
    def __init__(self, max_pullback_pct=0.05, min_trend_gain_pct=0.10):
        self.max_pullback_pct = max_pullback_pct
        self.min_trend_gain_pct = min_trend_gain_pct

    def identify_unbroken_trends(self, df):
        """
        Identify bullish trends where pullback from peak never exceeds max_pullback_pct.
        
        Algorithm:
        1. Iterate through candles.
        2. Track 'current_run_low' and 'current_run_high'.
        3. If price > current_run_high: New High. Update High.
        4. If price < current_run_high * (1 - threshold): 
           - Trend Broken. 
           - If (current_run_high - current_run_low) / current_run_low > min_gain:
             Record Trend.
           - Reset Trend: Start new trend from current low? Or search for next low?
             Simplified: Start new trend candidate from current candle.
        """
        trends = []
        
        if df.empty:
            return pd.DataFrame()
            
        # State variables
        start_idx = 0
        run_low = df.iloc[0]['low']
        run_high = df.iloc[0]['high']
        peak_idx = 0
        
        # Pre-calculate high/low arrays for speed
        highs = df['high'].values
        lows = df['low'].values
        timestamps = df['timestamp'].values
        closes = df['close'].values
        
        for i in range(1, len(df)):
            curr_high = highs[i]
            curr_low = lows[i]
            
            # Check for new high
            if curr_high > run_high:
                run_high = curr_high
                peak_idx = i
            
            # Check for lower low (potential new bottom if we are just starting)
            # Actually, if we haven't established a trend yet (gain is small), 
            # and we go lower than start, we should just reset start to lower low.
            current_gain = (run_high - run_low) / run_low
            
            if curr_low < run_low:
                if current_gain < self.min_trend_gain_pct:
                    # Not a valid trend yet, just dragging the bottom
                    run_low = curr_low
                    run_high = curr_high # Reset high too
                    start_idx = i
                    peak_idx = i
                    continue
            
            # Check for Break (Pullback > Threshold from Peak)
            pullback = (run_high - curr_low) / run_high
            
            if pullback > self.max_pullback_pct:
                # Trend Broken
                # Validate if it was a significant trend
                total_gain = (run_high - run_low) / run_low
                
                if total_gain >= self.min_trend_gain_pct:
                    trends.append({
                        'start_time': timestamps[start_idx],
                        'end_time': timestamps[peak_idx], # Trend ends at the peak, not the breakdown candle
                        'break_time': timestamps[i],
                        'start_price': run_low,
                        'end_price': run_high,
                        'gain_pct': total_gain,
                        'duration_candles': peak_idx - start_idx
                    })
                
                # Reset
                # Start searching for new trend from current candle
                # NOTE: In reality, we might need to find the next local minimum. 
                # But starting from current is a safe approximation for now.
                start_idx = i
                run_low = curr_low
                run_high = curr_high
                peak_idx = i
                
        # Handle active trend at the end
        total_gain = (run_high - run_low) / run_low
        if total_gain >= self.min_trend_gain_pct:
             trends.append({
                'start_time': timestamps[start_idx],
                'end_time': timestamps[peak_idx],
                'break_time': None, # Still active
                'start_price': run_low,
                'end_price': run_high,
                'gain_pct': total_gain,
                'duration_candles': peak_idx - start_idx
            })
            
        return pd.DataFrame(trends)

if __name__ == "__main__":
    # Test with dummy data
    print("Running Algorithm Test...")
    dates = pd.date_range(start='2024-01-01', periods=100, freq='15min')
    
    # Create a synthetic trend: 0-50 goes up, 50-60 dips, 60-100 goes up
    prices = [100 + i for i in range(50)] # 100 -> 149 (+49%)
    prices += [149 - i for i in range(10)] # 149 -> 139 (Dip 10/149 = 6.7% > 5%) -> Should break
    prices += [140 + i for i in range(40)] 
    
    df = pd.DataFrame({
        'timestamp': dates,
        'high': prices,
        'low': prices,
        'close': prices,
        'open': prices
    })
    
    analyzer = TrendAnalyzer(max_pullback_pct=0.05)
    trends = analyzer.identify_unbroken_trends(df)
    print(trends)
