import unittest
from unittest.mock import MagicMock, patch
import time
from live_grid_bot import PortfolioManager, GridBot, SURGE_THRESHOLD

class TestPortfolioManager(unittest.TestCase):
    def setUp(self):
        # Default setup: 1000 Total, 200 per life, 5x Lev, 2.0 Trigger, 38% Withdraw
        self.pm = PortfolioManager(1000.0, 200.0, 5, 2.0, 0.38)

    def test_initialization(self):
        """Test initial state after creation."""
        # Should have loaded 1st life immediately
        self.assertEqual(self.pm.master_balance, 800.0)
        self.assertEqual(self.pm.sub_balance, 200.0)
        self.assertEqual(self.pm.lives_used, 1)
        self.assertTrue(self.pm.is_alive)

    def test_profit_and_withdrawal(self):
        """Test profit accumulation and withdrawal trigger."""
        # Initial: Sub=200. Trigger at 200 * 2.0 = 400.
        
        # 1. Small profit (no trigger)
        self.pm.update_pnl(100.0) # Sub = 300
        self.assertEqual(self.pm.sub_balance, 300.0)
        self.assertEqual(self.pm.master_balance, 800.0) # No change
        
        # 2. Hit Trigger
        # Need +100 to hit 400. Let's add 110 to go to 410.
        self.pm.update_pnl(110.0) # Sub before withdraw = 410
        
        # Withdrawal Logic:
        # Withdraw Amount = 410 * 0.38 = 155.8
        # New Sub = 410 - 155.8 = 254.2
        # New Master = 800 + 155.8 = 955.8
        
        self.assertAlmostEqual(self.pm.sub_balance, 254.2, places=2)
        self.assertAlmostEqual(self.pm.master_balance, 955.8, places=2)
        self.assertAlmostEqual(self.pm.total_withdrawals, 155.8, places=2)

    def test_bust_and_reload(self):
        """Test busting the account and reloading lives."""
        # Life 1: Bust it
        self.pm.update_pnl(-200.0) # Sub = 0
        
        # Should reload automatically
        # Life 2
        self.assertEqual(self.pm.lives_used, 2)
        self.assertEqual(self.pm.sub_balance, 200.0)
        self.assertEqual(self.pm.master_balance, 600.0)
        
        # Bust Life 2, 3, 4, 5
        for i in range(3, 6):
            self.pm.update_pnl(-200.0)
            self.assertEqual(self.pm.lives_used, i)
            
        # Check state after Life 5 started (Master should be 0)
        self.assertEqual(self.pm.master_balance, 0.0)
        self.assertEqual(self.pm.sub_balance, 200.0)
        
        # Bust Life 5 (Final Death)
        self.pm.update_pnl(-200.0)
        self.assertFalse(self.pm.is_alive)
        self.assertEqual(self.pm.sub_balance, 0.0)
        
        # Try to update PnL on dead account
        self.pm.update_pnl(100.0)
        self.assertEqual(self.pm.sub_balance, 0.0) # Should not change

    def test_partial_reload(self):
        """Test reloading when master has less than full alloc."""
        self.pm.master_balance = 100.0 # Force low balance
        self.pm.sub_balance = 0 # Force reload need
        self.pm.reload()
        
        # Should take the last 100
        self.assertEqual(self.pm.sub_balance, 100.0)
        self.assertEqual(self.pm.master_balance, 0.0)
        self.assertTrue(self.pm.is_alive)


class TestGridBotLogic(unittest.TestCase):
    @patch('live_grid_bot.ccxt.binance')
    def setUp(self, mock_ccxt):
        self.bot = GridBot()
        self.bot.exchange = MagicMock()
        # Reset PM to known state
        self.bot.pm = PortfolioManager(1000.0, 200.0, 5, 2.0, 0.38)

    @patch('live_grid_bot.datetime')
    def test_time_filter_skip(self, mock_datetime):
        """Test that bot skips processing outside golden window."""
        # Mock time to 12:00 UTC (20:00 UTC+8) -> Outside 04-08
        mock_datetime.utcnow.return_value.hour = 12 
        
        # Mock process_symbol to see if it calls fetch_ohlcv
        # (If filtered, fetch_ohlcv shouldn't be called)
        self.bot.fetch_ohlcv = MagicMock()
        
        self.bot.process_symbol('BTC/USDT')
        self.bot.fetch_ohlcv.assert_not_called()

    @patch('live_grid_bot.datetime')
    def test_time_filter_pass(self, mock_datetime):
        """Test that bot processes inside golden window."""
        # Mock time to 21:00 UTC -> +8 = 05:00 (Inside 04-08)
        # 21 + 8 = 29 -> 29 % 24 = 5
        mock_datetime.utcnow.return_value.hour = 21
        
        self.bot.fetch_ohlcv = MagicMock(return_value=None) # Allow it to be called
        self.bot.process_symbol('BTC/USDT')
        self.bot.fetch_ohlcv.assert_called_once()

    def test_entry_signal(self):
        """Test entry signal triggering."""
        # Setup: Inside window (bypassed by mocking or ensuring datetime is correct, 
        # but let's just bypass the filter check by mocking process_symbol logic or just testing the core logic block)
        # Easier: Set TIME_FILTER_ENABLED = False in the instance or patch datetime
        
        with patch('live_grid_bot.datetime') as mock_datetime:
            mock_datetime.utcnow.return_value.hour = 21 # 05:00 UTC+8 (Valid)
            
            # Mock Candle: Open 100, Close 108 (+8% > 7% Surge)
            candle = [1700000000000, 100.0, 110.0, 99.0, 108.0, 1000.0]
            self.bot.fetch_ohlcv = MagicMock(return_value=candle)
            
            self.bot.execute_entry = MagicMock()
            
            self.bot.process_symbol('BTC/USDT')
            
            self.bot.execute_entry.assert_called_once_with('BTC/USDT', 100.0, 108.0)

    def test_dry_run_trade_simulation(self):
        """Test TP/SL simulation in Dry Run."""
        # Manually set a position
        self.bot.active_positions['ETH/USDT'] = {
            'entry_price': 2000.0,
            'size': 1000.0, # 200u * 5x
            'tp_price': 2100.0,
            'sl_price': 1960.0,
            'start_time': time.time()
        }
        
        # 1. Price moves to TP
        self.bot.pm.update_pnl = MagicMock()
        self.bot.simulate_trade_outcome('ETH/USDT', 2105.0)
        
        # Should call update_pnl with profit
        # Profit = Size * 0.05 = 1000 * 0.05 = 50
        self.bot.pm.update_pnl.assert_called_with(50.0)
        self.assertNotIn('ETH/USDT', self.bot.active_positions)

if __name__ == '__main__':
    unittest.main()
