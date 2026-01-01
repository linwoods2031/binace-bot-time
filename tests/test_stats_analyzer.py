import unittest
import pandas as pd
import numpy as np
import sys
import os

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules.stats_analyzer import StatsAnalyzer

class TestStatsAnalyzer(unittest.TestCase):
    def setUp(self):
        self.analyzer = StatsAnalyzer()
        
        # Create dummy trends data
        # We simulate clusters around 0.30 (30%) and 0.50 (50%)
        # 10 trends around 0.30
        # 10 trends around 0.50
        # 5 random trends
        gains = []
        gains.extend(np.random.normal(0.30, 0.02, 10)) # Mean 0.30, std 0.02
        gains.extend(np.random.normal(0.50, 0.02, 10)) # Mean 0.50, std 0.02
        gains.extend(np.random.uniform(0.10, 1.00, 5)) # Random noise
        
        self.trends_df = pd.DataFrame({
            'gain_pct': gains,
            'duration_candles': [10] * 25,
            'symbol': ['BTC/USDT'] * 25
        })

    def test_analyze_distribution(self):
        dist = self.analyzer.analyze_distribution(self.trends_df, bins=10)
        
        self.assertIsInstance(dist, pd.DataFrame)
        self.assertFalse(dist.empty)
        self.assertIn('count', dist.columns)
        self.assertIn('bin_start', dist.columns)
        
        # Total counts should match input size
        self.assertEqual(dist['count'].sum(), 25)

    def test_check_clusters(self):
        targets = [0.30, 0.50]
        results = self.analyzer.check_clusters(self.trends_df, targets=targets, tolerance=0.05)
        
        self.assertIsInstance(results, dict)
        
        # We expect significant hits for 0.30 and 0.50
        # Since we generated 10 for each with small std dev, most should be within tolerance
        self.assertGreaterEqual(results[0.30]['count'], 5)
        self.assertGreaterEqual(results[0.50]['count'], 5)
        
    def test_empty_input(self):
        empty_df = pd.DataFrame()
        dist = self.analyzer.analyze_distribution(empty_df)
        self.assertTrue(dist.empty)
        
        clusters = self.analyzer.check_clusters(empty_df)
        self.assertEqual(clusters, {})

if __name__ == '__main__':
    unittest.main()
