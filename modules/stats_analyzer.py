import pandas as pd
import numpy as np

class StatsAnalyzer:
    def __init__(self):
        pass

    def analyze_distribution(self, trends_df, bins=20):
        """
        Analyze the distribution of trend gains.
        Returns a DataFrame with bin ranges and counts.
        """
        if trends_df.empty:
            return pd.DataFrame()
            
        # Use numpy histogram to calculate distribution
        counts, bin_edges = np.histogram(trends_df['gain_pct'], bins=bins)
        
        # Create result DataFrame
        result = []
        for i in range(len(counts)):
            result.append({
                'bin_start': bin_edges[i],
                'bin_end': bin_edges[i+1],
                'count': counts[i],
                'percentage': counts[i] / len(trends_df)
            })
            
        return pd.DataFrame(result)

    def check_clusters(self, trends_df, targets=[0.30, 0.50, 1.00], tolerance=0.05):
        """
        Check if trend gains cluster around specific targets.
        Returns a dict with target -> count/percentage.
        """
        if trends_df.empty:
            return {}
            
        results = {}
        total_trends = len(trends_df)
        
        for target in targets:
            # Filter trends within target +/- tolerance
            lower_bound = target - tolerance
            upper_bound = target + tolerance
            
            mask = (trends_df['gain_pct'] >= lower_bound) & (trends_df['gain_pct'] <= upper_bound)
            count = mask.sum()
            
            results[target] = {
                'count': int(count),
                'percentage': float(count / total_trends) if total_trends > 0 else 0.0,
                'target': target,
                'tolerance': tolerance
            }
            
        return results
