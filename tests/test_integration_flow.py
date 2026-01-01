import unittest
import pandas as pd
import os
import sys
import shutil

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from utils.data_loader import DataLoader
from modules.trend_algo import TrendAnalyzer
from modules.stats_analyzer import StatsAnalyzer

class TestIntegrationFlow(unittest.TestCase):
    def setUp(self):
        # Setup a test config
        self.test_config_path = 'tests/config_integration.json'
        with open(self.test_config_path, 'w') as f:
            f.write('''
            {
                "data_settings": {
                    "timeframe": "15m",
                    "days_to_fetch": 1,
                    "fetch_all_symbols": false,
                    "exclude_symbols": []
                },
                "trend_settings": {
                    "max_pullback_pct": 0.05,
                    "min_trend_gain_pct": 0.02
                },
                "stats_thresholds": {
                    "targets": [0.05, 0.10],
                    "drawdown_trigger_pct": 0.05
                }
            }
            ''')
            
        self.loader = DataLoader(config_path=self.test_config_path)
        self.trend_analyzer = TrendAnalyzer(max_pullback_pct=0.05, min_trend_gain_pct=0.02)
        self.stats_analyzer = StatsAnalyzer()
        self.test_symbol = 'ETH/USDT'
        self.data_dir = 'data'

    def tearDown(self):
        # Cleanup
        if os.path.exists(self.test_config_path):
            os.remove(self.test_config_path)
        
        # Clean up downloaded test file
        safe_symbol = self.test_symbol.replace('/', '_')
        file_path = f"{self.data_dir}/{safe_symbol}_15m.csv"
        if os.path.exists(file_path):
            os.remove(file_path)

    def test_full_workflow(self):
        print("\n=== Starting Integration Test ===")
        
        # Step 1: Fetch Data
        print(f"1. Fetching data for {self.test_symbol}...")
        df = self.loader.fetch_historical_data(self.test_symbol)
        self.assertFalse(df.empty, "Data fetch failed")
        
        # Save to verify file operations
        file_path = self.loader.save_to_cache(df, self.test_symbol)
        self.assertTrue(os.path.exists(file_path))
        print("   Data fetched and saved.")

        # Step 2: Analyze Trends
        print("2. Identifying trends...")
        trends_df = self.trend_analyzer.identify_unbroken_trends(df)
        
        # Note: It's possible no trends are found in just 1 day of data depending on market conditions
        # But we check that the code runs without error and returns a DataFrame
        self.assertIsInstance(trends_df, pd.DataFrame)
        print(f"   Found {len(trends_df)} trends.")
        
        # Step 3: Statistical Analysis
        print("3. Running statistical analysis...")
        if not trends_df.empty:
            dist = self.stats_analyzer.analyze_distribution(trends_df)
            self.assertFalse(dist.empty)
            print("   Distribution analysis complete.")
            
            clusters = self.stats_analyzer.check_clusters(trends_df, targets=[0.02, 0.05])
            self.assertIsInstance(clusters, dict)
            print("   Cluster analysis complete.")
            print(f"   Clusters found: {clusters}")
        else:
            print("   Skipping stats (no trends found), but flow logic is verified.")
            
        print("=== Integration Test Complete ===")

if __name__ == '__main__':
    unittest.main()
