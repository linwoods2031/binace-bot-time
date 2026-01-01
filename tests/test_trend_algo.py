import unittest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sys
import os

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules.trend_algo import TrendAnalyzer

class TestTrendAlgo(unittest.TestCase):
    def setUp(self):
        self.analyzer = TrendAnalyzer(max_pullback_pct=0.05, min_trend_gain_pct=0.10)

    def create_synthetic_data(self, price_pattern):
        dates = pd.date_range(start='2024-01-01', periods=len(price_pattern), freq='15min')
        return pd.DataFrame({
            'timestamp': dates,
            'high': price_pattern,
            'low': price_pattern,
            'close': price_pattern,
            'open': price_pattern
        })

    def test_clean_uptrend(self):
        # 100 -> 120 (+20%), no pullback
        prices = np.linspace(100, 120, 20)
        df = self.create_synthetic_data(prices)
        trends = self.analyzer.identify_unbroken_trends(df)
        
        self.assertEqual(len(trends), 1)
        self.assertAlmostEqual(trends.iloc[0]['gain_pct'], 0.20, places=2)

    def test_trend_break(self):
        # 100 -> 150 (+50%)
        # Then dip to 135 (10% drop) -> Should break
        leg1 = np.linspace(100, 150, 50)
        leg2 = np.linspace(149, 135, 10) 
        prices = np.concatenate([leg1, leg2])
        
        df = self.create_synthetic_data(prices)
        trends = self.analyzer.identify_unbroken_trends(df)
        
        self.assertEqual(len(trends), 1)
        self.assertAlmostEqual(trends.iloc[0]['end_price'], 150, places=1)
        # Verify break logic
        # Peak 150, Dip 135. Pullback = 15/150 = 10% > 5%. Break confirmed.

    def test_small_pullback_continuation(self):
        # 100 -> 120
        # Dip to 118 (small dip, < 5%)
        # Continue to 140
        leg1 = np.linspace(100, 120, 20)
        dip = np.linspace(119, 118, 5) # 120->118 is 1.6% dip
        leg2 = np.linspace(119, 140, 20)
        prices = np.concatenate([leg1, dip, leg2])
        
        df = self.create_synthetic_data(prices)
        trends = self.analyzer.identify_unbroken_trends(df)
        
        # Should be ONE continuous trend from 100 to 140
        self.assertEqual(len(trends), 1)
        self.assertAlmostEqual(trends.iloc[0]['end_price'], 140, places=1)
        self.assertAlmostEqual(trends.iloc[0]['start_price'], 100, places=1)

    def test_empty_dataframe(self):
        """Test handling of empty DataFrame"""
        df = pd.DataFrame()
        trends = self.analyzer.identify_unbroken_trends(df)
        self.assertTrue(trends.empty)
        
    def test_insufficient_data(self):
        """Test data with only 1 row"""
        df = self.create_synthetic_data([100])
        trends = self.analyzer.identify_unbroken_trends(df)
        self.assertTrue(trends.empty)

    def test_no_trends_found(self):
        """Test data that goes purely sideways or down"""
        # 100 -> 90 -> 80
        prices = np.linspace(100, 80, 20)
        df = self.create_synthetic_data(prices)
        trends = self.analyzer.identify_unbroken_trends(df)
        self.assertTrue(trends.empty)

if __name__ == '__main__':
    unittest.main()
