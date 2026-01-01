import unittest
import pandas as pd
import os
import sys
import shutil

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from utils.data_loader import DataLoader

class TestDataLoaderIntegration(unittest.TestCase):
    def setUp(self):
        # Use the test config we just created
        self.config_path = os.path.join(os.path.dirname(__file__), 'config_test.json')
        self.loader = DataLoader(config_path=self.config_path)
        self.test_symbol = 'BNB/USDT'
        self.test_data_dir = 'data'

    def tearDown(self):
        # Clean up data directory if created during test
        # Be careful not to delete real data if running in production env, 
        # but here we assume 'data' dir contains what we just downloaded or we are safe to clean specific file.
        # For safety, we only delete the specific test file.
        safe_symbol = self.test_symbol.replace('/', '_')
        file_path = f"{self.test_data_dir}/{safe_symbol}_15m.csv"
        if os.path.exists(file_path):
            os.remove(file_path)

    def test_1_get_symbols(self):
        """Test fetching symbol list from Binance"""
        symbols = self.loader.get_all_usdt_symbols()
        print(f"\nFetched {len(symbols)} symbols")
        self.assertIsInstance(symbols, list)
        self.assertGreater(len(symbols), 0)
        # Check a known symbol exists
        self.assertIn('BTC/USDT', symbols)

    def test_2_fetch_data(self):
        """Test fetching historical data for 1 day"""
        print(f"\nFetching data for {self.test_symbol}...")
        df = self.loader.fetch_historical_data(self.test_symbol)
        
        self.assertIsInstance(df, pd.DataFrame)
        self.assertFalse(df.empty, "DataFrame should not be empty")
        
        required_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        for col in required_cols:
            self.assertIn(col, df.columns)
            
        # 1 day of 15m data should be roughly 24 * 4 = 96 rows
        # Allow some margin for partial days or API limits
        print(f"Downloaded {len(df)} rows")
        self.assertGreater(len(df), 50) 
        
    def test_3_save_cache(self):
        """Test saving data to CSV"""
        # Create a dummy DF to save, to avoid dependency on network fetch
        df = pd.DataFrame({
            'timestamp': pd.date_range(start='2024-01-01', periods=10, freq='15min'),
            'open': [100]*10, 'high': [105]*10, 'low': [95]*10, 'close': [102]*10, 'volume': [1000]*10
        })
        
        path = self.loader.save_to_cache(df, self.test_symbol)
        self.assertTrue(os.path.exists(path))
        
        # Verify content
        loaded_df = pd.read_csv(path)
        self.assertEqual(len(loaded_df), 10)

if __name__ == '__main__':
    unittest.main()
