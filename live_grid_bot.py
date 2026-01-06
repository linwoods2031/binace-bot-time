import ccxt
import time
import logging
import json
import os
import fcntl
import hashlib
from datetime import datetime, timezone
import sys
import argparse
# from dotenv import load_dotenv  # Removed .env dependency

# -----------------------------------------------------------------------------
# Configuration Setup
# -----------------------------------------------------------------------------
parser = argparse.ArgumentParser(description='Binance Grid Bot (Multi-User)')
parser.add_argument('--config', type=str, required=True, help='Path to bot configuration JSON file')
args = parser.parse_args()

# 1. Load Configuration
CONFIG_PATH = os.path.abspath(args.config)
print(f"🔧 Loading configuration from: {CONFIG_PATH}")

if not os.path.exists(CONFIG_PATH):
    print(f"❌ Configuration file not found: {CONFIG_PATH}")
    sys.exit(1)

with open(CONFIG_PATH, 'r') as f:
    BOT_CONFIG = json.load(f)

# Load API Keys (Assuming keys.json is in the same directory as bot config)
USER_DIR = os.path.dirname(CONFIG_PATH)
KEYS_PATH = os.path.join(USER_DIR, 'keys.json')

if not os.path.exists(KEYS_PATH):
    print(f"❌ Keys file not found: {KEYS_PATH}")
    sys.exit(1)

with open(KEYS_PATH, 'r') as f:
    KEYS_CONFIG = json.load(f)

# Support new multi-key structure: {"alias": {"api_key": "...", "secret_key": "..."}}
API_KEY_ALIAS = BOT_CONFIG.get('api_key_alias')

if API_KEY_ALIAS:
    # New mode: Look up by alias
    if API_KEY_ALIAS not in KEYS_CONFIG:
        print(f"❌ API Key Alias '{API_KEY_ALIAS}' not found in keys.json")
        sys.exit(1)
    
    API_KEY = KEYS_CONFIG[API_KEY_ALIAS].get('api_key')
    API_SECRET = KEYS_CONFIG[API_KEY_ALIAS].get('secret_key')
    
    # Special handling for Paper Trading
    if API_KEY == "PAPER_TRADING_KEY":
        print("⚠️ PAPER TRADING MODE DETECTED: Forcing Dry Run.")
        # Ensure Dry Run is ON
        BOT_CONFIG['settings']['dry_run'] = True
        # In this mode, we don't need real keys for CCXT if we are not fetching real balance
        # However, ccxt.binance requires valid format keys or it might error on init if we try to use private endpoints.
        # But since we force dry_run, we should ensure PortfolioManager uses simulated balance.
        # We'll pass dummy keys to CCXT but we must handle init errors gracefully or use public-only mode if supported.
        # For simplicity, we keep the dummy strings, and rely on try-except blocks later.
else:
    # Fallback/Legacy mode: keys.json is flat
    API_KEY = KEYS_CONFIG.get('api_key')
    API_SECRET = KEYS_CONFIG.get('secret_key')

if not API_KEY or not API_SECRET:
    print("❌ API credentials missing or invalid")
    sys.exit(1)

# 2. PID Lock Mechanism (Prevent Double Execution)
# Generate a unique lock file based on the config path hash
config_hash = hashlib.md5(CONFIG_PATH.encode()).hexdigest()
LOCK_FILE = f"/tmp/bot_{config_hash}.lock"

try:
    lock_fd = open(LOCK_FILE, 'w')
    # Try to acquire an exclusive lock (non-blocking)
    fcntl.lockf(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    # Write PID to lock file
    lock_fd.write(str(os.getpid()))
    lock_fd.flush()
    print(f"🔒 Lock acquired: {LOCK_FILE} (PID: {os.getpid()})")
except IOError:
    print(f"❌ Error: Bot instance for this config is ALREADY RUNNING!")
    print(f"🔒 Lock file held: {LOCK_FILE}")
    sys.exit(1)

# -----------------------------------------------------------------------------
# Configuration Parsing
# -----------------------------------------------------------------------------
# Strategy Parameters
STRATEGY_PARAMS = BOT_CONFIG.get('strategy', {}).get('params', {})
SURGE_THRESHOLD = STRATEGY_PARAMS.get('surge_threshold', 0.07)
GRID_LEVELS = STRATEGY_PARAMS.get('grid_levels', [0.382, 0.5, 0.618])
GRID_WEIGHTS = STRATEGY_PARAMS.get('grid_weights', [0.3, 0.3, 0.4])
TIME_FILTER = STRATEGY_PARAMS.get('time_filter', {})
TIME_FILTER_ENABLED = TIME_FILTER.get('enabled', True)
TIME_FILTER_START = TIME_FILTER.get('start', 4)
TIME_FILTER_END = TIME_FILTER.get('end', 8)

# Risk Parameters
RISK_PARAMS = BOT_CONFIG.get('risk_control', {})
LEVERAGE = RISK_PARAMS.get('leverage', 5)
WITHDRAW_RATIO = RISK_PARAMS.get('withdraw_ratio', 0.38)
TRIGGER_MULTIPLIER = RISK_PARAMS.get('trigger_multiplier', 2.0)
STOP_LOSS_BUFFER = RISK_PARAMS.get('stop_loss_buffer', 0.01)
TAKE_PROFIT_RATIO = RISK_PARAMS.get('take_profit_ratio', 1.5)

# Settings
SETTINGS = BOT_CONFIG.get('settings', {})
IS_SANDBOX = SETTINGS.get('is_sandbox', False)
DRY_RUN = SETTINGS.get('dry_run', False)  # This will be True if forced above

# Symbols will be loaded dynamically
SYMBOLS = []

# -----------------------------------------------------------------------------
# Portfolio Manager
# -----------------------------------------------------------------------------
class PortfolioManager:
    def __init__(self, exchange, leverage, trigger_mult, withdraw_ratio, dry_run=True):
        self.exchange = exchange
        self.leverage = leverage
        self.trigger_mult = trigger_mult
        self.withdraw_ratio = withdraw_ratio
        self.dry_run = dry_run
        
        self.spot_balance = 0.0
        self.future_balance = 0.0
        self.alloc_per_life = 0.0
        self.lives_used = 0
        self.total_withdrawals = 0.0
        self.is_alive = True
        
        # Initial Sync
        self.sync_and_allocate()

    def sync_and_allocate(self):
        """
        1. Fetch real Spot and Future balances.
        2. Calculate Total Equity = Spot + Future.
        3. Determine Life Size = Total / 5.
        4. Rebalance Future account to match Life Size.
        """
        logging.info("🏦 Syncing balances from Binance...")
        
        try:
            # Try to fetch real balances first
            spot_data = self.exchange.fetch_balance({'type': 'spot'})
            future_data = self.exchange.fetch_balance({'type': 'future'})
            
            self.spot_balance = float(spot_data.get('USDT', {}).get('free', 0))
            self.future_balance = float(future_data.get('USDT', {}).get('free', 0))
            
            logging.info(f"✅ Real Balances Fetched: Spot={self.spot_balance:.2f}U, Future={self.future_balance:.2f}U")
            
        except Exception as e:
            if self.dry_run:
                logging.warning(f"⚠️ Could not fetch real balances ({e}). Using SIMULATED values for Dry Run.")
                self.spot_balance = 800.0
                self.future_balance = 200.0
            else:
                logging.error(f"❌ Error fetching balances: {e}")
                self.is_alive = False
                return

        total_equity = self.spot_balance + self.future_balance
        
        if total_equity < 10: 
            logging.error(f"❌ Total Equity too low ({total_equity} USDT). Cannot proceed.")
            self.is_alive = False
            return

        self.alloc_per_life = total_equity / 5.0
        
        logging.info(f"💰 Total Equity: {total_equity:.2f}U")
        logging.info(f"🎯 Target Life Size (1/5): {self.alloc_per_life:.2f}U")

        # Initial Rebalancing
        diff = self.future_balance - self.alloc_per_life
        
        if abs(diff) > 5.0: # Threshold to avoid dust transfers
            if diff > 0:
                # Futures has too much -> Move to Spot
                self._transfer(diff, 'future', 'spot')
            else:
                # Futures has too little -> Move from Spot
                self._transfer(abs(diff), 'spot', 'future')
        else:
            logging.info("✅ Balances already balanced.")
        
        self.is_alive = True

    def _transfer(self, amount, from_type, to_type):
        """Execute transfer between Spot and Future."""
        if amount <= 0: return

        logging.info(f"🔄 TRANSFER REQUEST: {amount:.2f}U from {from_type.upper()} to {to_type.upper()}")
        
        if self.dry_run:
            logging.info(f"🧪 [DRY RUN] Simulated transfer of {amount:.2f}U.")
            if from_type == 'spot':
                self.spot_balance -= amount
                self.future_balance += amount
            else:
                self.future_balance -= amount
                self.spot_balance += amount
            return

        try:
            # ccxt binance transfer structure: transfer(code, amount, fromAccount, toAccount)
            self.exchange.transfer('USDT', amount, from_type, to_type)
            logging.info("✅ Transfer Successful!")
            
            # Update local cache
            if from_type == 'spot':
                self.spot_balance -= amount
                self.future_balance += amount
            else:
                self.future_balance -= amount
                self.spot_balance += amount
                
        except Exception as e:
            logging.error(f"❌ Transfer Failed: {e}")

    def get_position_size(self):
        """Return position size in USDT (including leverage)."""
        if not self.is_alive:
            return 0
        return self.future_balance * self.leverage

    def update_pnl(self, pnl_amount):
        """Update balance after a trade closes (Used in Dry Run mainly)."""
        if not self.is_alive: return

        self.future_balance += pnl_amount
        logging.info(f"Balance Update: {pnl_amount:+.2f}U -> Sub-Account: {self.future_balance:.2f}U")
        self.check_transfer_conditions()

    def check_transfer_conditions(self):
        """Check if we need to Reload or Withdraw."""
        if not self.is_alive: return

        # 1. Check for Bust (Reload)
        if self.future_balance <= 5.0: # Margin Call / Bust
            logging.warning(f"💥 BUSTED! Life #{self.lives_used} lost.")
            self.reload()
            return

        # 2. Check for Withdrawal Trigger
        trigger_amount = self.alloc_per_life * self.trigger_mult
        
        if self.future_balance >= trigger_amount:
            self._execute_withdrawal()

    def reload(self):
        """Reload sub-account from spot balance if possible."""
        if self.spot_balance >= self.alloc_per_life:
            self.lives_used += 1
            logging.info(f"💰 RELOAD: Life #{self.lives_used} started.")
            self._transfer(self.alloc_per_life, 'spot', 'future')
        elif self.spot_balance > 0:
            self.lives_used += 1
            logging.info(f"⚠️ FINAL STAND: Life #{self.lives_used} started with remaining {self.spot_balance:.2f}U.")
            self._transfer(self.spot_balance, 'spot', 'future')
        else:
            self.is_alive = False
            logging.error("💀 GAME OVER: No capital remaining.")

    def _execute_withdrawal(self):
        """Execute withdrawal logic based on ratio."""
        withdraw_amount = self.future_balance * self.withdraw_ratio
        
        logging.info(f"🎉 WITHDRAWAL TRIGGERED! Balance hit {self.future_balance:.2f}U.")
        self._transfer(withdraw_amount, 'future', 'spot')
        self.total_withdrawals += withdraw_amount


# -----------------------------------------------------------------------------
# Bot Logic
# -----------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class GridBot:
    def __init__(self):
        self.exchange = ccxt.binance({
            'apiKey': API_KEY,
            'secret': API_SECRET,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
        if IS_SANDBOX:
            self.exchange.set_sandbox_mode(True)
            
        self.active_orders = {}    
        self.active_positions = {} 
        
        # Load Symbols
        self.symbols = []
        self.load_all_futures_symbols()

        # Initialize Portfolio Manager
        self.pm = PortfolioManager(
            exchange=self.exchange,
            leverage=LEVERAGE,
            trigger_mult=TRIGGER_MULTIPLIER,
            withdraw_ratio=WITHDRAW_RATIO,
            dry_run=DRY_RUN
        )
        
        logger.info(f"Bot initialized. Dry Run: {DRY_RUN}")
        logger.info(f"Portfolio: 5 Lives. Trigger: {TRIGGER_MULTIPLIER}x. Withdraw: {WITHDRAW_RATIO*100}%.")

    def load_all_futures_symbols(self):
        """Fetch all USDT-Margined Perpetual Contracts."""
        try:
            logger.info("🌍 Fetching all markets from Binance...")
            markets = self.exchange.load_markets()
            
            self.symbols = []
            for symbol, market in markets.items():
                if (market['linear'] and             # USDT-Margined
                    market['swap'] and               # Perpetual
                    market['quote'] == 'USDT' and    # Quote is USDT
                    market['active']):               # Currently trading
                    self.symbols.append(symbol)
            
            logger.info(f"✅ Loaded {len(self.symbols)} USDT Perpetual Contracts.")
            
        except Exception as e:
            logger.error(f"❌ Failed to load markets: {e}")
            # Fallback to a small list if API fails
            self.symbols = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'DOGE/USDT']
            logger.warning(f"⚠️ Using fallback list of {len(self.symbols)} symbols.")

    def fetch_ohlcv(self, symbol):
        try:
            candles = self.exchange.fetch_ohlcv(symbol, '15m', limit=2)
            if len(candles) < 2: return None
            return candles[-2] 
        except Exception as e:
            logger.error(f"Error fetching {symbol}: {e}")
            return None

    def process_symbol(self, symbol):
        # Time Filter
        utc_now = datetime.now(timezone.utc)
        utc8_hour = (utc_now.hour + 8) % 24
        
        if TIME_FILTER_ENABLED and not (TIME_FILTER_START <= utc8_hour < TIME_FILTER_END):
            # Outside Golden Window
            return

        candle = self.fetch_ohlcv(symbol)
        if not candle: return
        
        ts, open_p, high, low, close_p, vol = candle
        surge_pct = (close_p - open_p) / open_p
        
        # Entry Signal
        if symbol not in self.active_positions and symbol not in self.active_orders:
            if surge_pct > SURGE_THRESHOLD:
                if not self.pm.is_alive:
                    logger.warning("Signal found but NO LIVES LEFT!")
                    return

                logger.info(f"🚀 SIGNAL: {symbol} +{surge_pct*100:.2f}%")
                self.execute_entry(symbol, open_p, close_p)
        
        # Monitor Active Trades (Simulation for Dry Run)
        if DRY_RUN and symbol in self.active_positions:
            self.simulate_trade_outcome(symbol, close_p)

    def execute_entry(self, symbol, open_p, close_p):
        position_size = self.pm.get_position_size()
        
        logger.info(f"Opening Trade on {symbol}. Size: {position_size:.2f}U (Lev {LEVERAGE}x)")
        
        # In a real bot, we would place orders here.
        # For this template, we track the position.
        self.active_positions[symbol] = {
            'entry_price': close_p,
            'size': position_size,
            'tp_price': close_p * (1 + 0.05), # Simplified TP for demo
            'sl_price': close_p * (1 - 0.02), # Simplified SL for demo
            'start_time': time.time()
        }

    def simulate_trade_outcome(self, symbol, current_price):
        """
        Simulate TP/SL hits for Dry Run to test Money Management Logic.
        In real bot, this would be replaced by checking order status.
        """
        pos = self.active_positions[symbol]
        
        # Randomly simulate win/loss for testing the Portfolio Manager logic
        # (Or use actual price if we want to paper trade real time)
        
        # For demonstration of the Money Management Logic:
        # Let's assume we use real price to check TP/SL
        
        pnl = 0
        closed = False
        
        if current_price >= pos['tp_price']:
            logger.info(f"✅ TP Hit: {symbol}")
            pnl = pos['size'] * 0.05 # 5% profit on position
            closed = True
        elif current_price <= pos['sl_price']:
            logger.info(f"❌ SL Hit: {symbol}")
            pnl = -pos['size'] * 0.02 # 2% loss on position
            closed = True
            
        if closed:
            # Update Portfolio
            self.pm.update_pnl(pnl)
            del self.active_positions[symbol]

    def run(self):
        logger.info("Bot started... Press Ctrl+C to stop")
        last_heartbeat = time.time()
        
        while True:
            try:
                # Reload symbols occasionally (e.g., every 24h) or just use the initial list
                # For now, we iterate the loaded list.
                
                logger.info(f"🔄 Scanning {len(self.symbols)} symbols...")
                
                for symbol in self.symbols:
                    self.process_symbol(symbol)
                    # Removed sleep(1) to speed up loop. CCXT rate limiter will handle pacing.
                    # time.sleep(0.1) # Optional small delay if CPU usage is too high
                
                # Heartbeat
                if time.time() - last_heartbeat > 60:
                    logger.info(f"💓 Alive. Sub-Bal: {self.pm.future_balance:.2f}U. Lives: {self.pm.lives_used}")
                    last_heartbeat = time.time()
                    
                time.sleep(10)
            except KeyboardInterrupt:
                logger.info("Stopping...")
                break
            except Exception as e:
                logger.error(f"Error in main loop: {e}")
                time.sleep(5)

if __name__ == "__main__":
    bot = GridBot()
    bot.run()
