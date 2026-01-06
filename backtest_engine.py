import ccxt
import pandas as pd
import numpy as np
import time
import os
import glob
import pickle
import gzip
from datetime import datetime, timedelta

DATA_DIR = "data/historical"


class DataHandler:
    def __init__(self):
        self.exchange = ccxt.binance()
        
    def load_all_local_data(self):
        """Load all CSV files from local directory."""
        data_map = {}
        files = glob.glob(os.path.join(DATA_DIR, "*_15m.csv"))
        print(f"� Found {len(files)} local data files.")
        
        for f in files:
            try:
                # Extract symbol from filename: BTCUSDT_15m.csv -> BTC/USDT
                # Note: Filenames might not contain slash
                basename = os.path.basename(f).replace('_15m.csv', '')
                # Basic restoration of slash if needed, or keep as is
                # For consistency with engine, we'll keep as key
                symbol = basename 
                
                df = pd.read_csv(f)
                df['datetime'] = pd.to_datetime(df['datetime'])
                df.set_index('datetime', inplace=True)
                df.sort_index(inplace=True)
                data_map[symbol] = df
            except Exception as e:
                print(f"⚠️ Error loading {f}: {e}")
                
        return data_map

    def fetch_all_usdt_symbols(self):
        """Fetch ALL USDT-margined perpetual symbols."""
        try:
            print("🔍 Scanning all USDT perpetual markets...")
            markets = self.exchange.load_markets()
            symbols = []
            for symbol, market in markets.items():
                # Check for USDT linear perp
                is_usdt = market.get('quote') == 'USDT'
                is_perp = market.get('linear') == True or market.get('swap') == True or market.get('contract') == True
                if is_usdt and is_perp:
                    symbols.append(symbol)
            
            print(f"✅ Found {len(symbols)} USDT pairs.")
            return symbols
        except Exception as e:
            print(f"❌ Error scanning markets: {e}")
            return ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT']

    def fetch_top_symbols(self, limit=20):
        try:
            tickers = self.exchange.fetch_tickers()
            valid_tickers = []
            for symbol, ticker in tickers.items():
                if symbol.endswith('/USDT') and ticker['quoteVolume']:
                    valid_tickers.append(ticker)
            valid_tickers.sort(key=lambda x: x['quoteVolume'], reverse=True)
            return [t['symbol'] for t in valid_tickers[:limit]]
        except:
            return ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT']

    def fetch_missing_data(self, symbols, days=90, progress_callback=None):
        """Fetch data only if not present locally."""
        start_ts = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
        
        count = 0
        total = len(symbols)
        
        for i, symbol in enumerate(symbols):
            if progress_callback:
                progress_callback(i, total, symbol)
                
            safe_sym = symbol.replace('/', '')
            file_path = os.path.join(DATA_DIR, f"{safe_sym}_15m.csv")
            
            if not os.path.exists(file_path):
                print(f"📥 Downloading missing: {symbol}")
                ohlcv = self._download_data(symbol, '15m', start_ts)
                if ohlcv:
                    df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                    df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
                    df.set_index('datetime', inplace=True)
                    df.to_csv(file_path)
                    count += 1
        
        # Final callback to ensure 100%
        if progress_callback:
            progress_callback(total, total, "Done")
            
        return count

    def _download_data(self, symbol, timeframe, since):
        all_ohlcv = []
        now = self.exchange.milliseconds()
        while since < now:
            try:
                ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, since, limit=1000)
                if not ohlcv: break
                since = ohlcv[-1][0] + 1
                all_ohlcv.extend(ohlcv)
                time.sleep(0.1)
            except: break
        return all_ohlcv

class Portfolio:
    def __init__(self, initial_capital=1000.0):
        self.balance = initial_capital
        self.positions = {} # {symbol: {size, entry_price, entry_time}}
        self.trade_history = []
        
    def update_pnl(self, current_prices):
        equity = self.balance
        for sym, pos in self.positions.items():
            # If we have price for this symbol at this timestamp
            price = current_prices.get(sym)
            if price:
                pnl = (price - pos['entry_price']) / pos['entry_price'] * pos['size']
                equity += pnl
        return equity

class BacktestEngine:
    def __init__(self):
        self.data_handler = DataHandler()
        
    def _clean(self, val):
        """Helper to convert numpy types to native python types for serialization safety."""
        if hasattr(val, 'item'): return val.item()
        if hasattr(val, 'isoformat'): return val.isoformat() # Convert Timestamp to str
        return val

    def precompute_replay(self, strategy_params, risk_params, ignore_hours=None):
        """
        The Core Logic: Calculate First, Replay Later.
        Returns a list of 'Frame' objects for the UI to play.
        """
        # 1. Load All Data (Vectorized)
        data_map = self.data_handler.load_all_local_data()
        if not data_map:
            print("❌ No local data found!")
            return []
            
        # Ensure BTC is loaded for context (handle naming diffs)
        btc_key = next((k for k in data_map if 'BTC' in k), None)
        if not btc_key: return []
        
        # 2. Vectorized Signal Scan (Map Phase)
        # We create a global timeline based on BTC
        global_index = data_map[btc_key].index
        events = [] # List of (timestamp, symbol, type, price)
        
        surge_thresh = strategy_params.get('surge_threshold', 0.07)
        
        print("⚡ Vectorized scanning of all symbols...")
        for sym, df in data_map.items():
            if sym == btc_key: continue
            
            # Calculate Surge
            # (Close - Open) / Open
            # Optimized: using numpy arrays
            opens = df['open'].values
            closes = df['close'].values
            timestamps = df.index
            
            surges = (closes - opens) / opens
            
            # Find indices where surge > threshold
            # Also apply time filter here if possible, but loop is safer for complex time logic
            # Let's do a mask
            mask = surges > surge_thresh
            
            if ignore_hours:
                # Vectorized time filter is hard, let's filter after finding candidates
                candidate_indices = np.where(mask)[0]
                for idx in candidate_indices:
                    ts = timestamps[idx]
                    h = ts.hour
                    skip = False
                    for s, e in ignore_hours:
                        if s <= h < e: skip = True
                    if not skip:
                        events.append({
                            'timestamp': ts,
                            'symbol': sym,
                            'type': 'OPEN',
                            'price': closes[idx]
                        })
            else:
                candidate_indices = np.where(mask)[0]
                for idx in candidate_indices:
                    events.append({
                        'timestamp': timestamps[idx],
                        'symbol': sym,
                        'type': 'OPEN',
                        'price': closes[idx]
                    })

        # Sort events by time
        events.sort(key=lambda x: x['timestamp'])
        print(f"✅ Found {len(events)} entry signals.")
        
        # 3. Simulate Portfolio (Reduce Phase)
        # We need to step through the global timeline to manage positions (TP/SL)
        # AND handle the Entry events we just found.
        
        portfolio = Portfolio()
        replay_frames = []
        
        # State
        active_events_idx = 0
        total_events = len(events)
        
        stop_loss = risk_params.get('stop_loss', 0.01)
        take_profit = risk_params.get('take_profit', 0.05)
        leverage = risk_params.get('leverage', 5)
        
        print("🎬 Simulating portfolio timeline...")
        
        # Optimization: We don't iterate every minute. We iterate every 15m step of BTC.
        for ts in global_index:
            btc_price = data_map[btc_key].loc[ts]['close']
            
            frame_signals = []
            pause = False
            focus_sym = None
            focus_price = 0
            
            # A. Process Pending Entry Events at this timestamp
            while active_events_idx < total_events:
                ev = events[active_events_idx]
                if ev['timestamp'] == ts:
                    # Try to open
                    if len(portfolio.positions) < 3 and ev['symbol'] not in portfolio.positions:
                        size = 200 * leverage
                        portfolio.positions[ev['symbol']] = {
                            'entry_price': self._clean(ev['price']),
                            'size': self._clean(size),
                            'entry_time': ts
                        }
                        
                        portfolio.trade_history.append({
                            'Time': self._clean(ts),
                            'Symbol': ev['symbol'],
                            'Action': 'OPEN',
                            'Price': self._clean(ev['price']),
                            'Size': self._clean(size),
                            'PnL': 0.0
                        })
                        
                        frame_signals.append({
                            'symbol': ev['symbol'], 'action': 'OPEN', 'price': self._clean(ev['price'])
                        })
                        focus_sym = ev['symbol']
                        focus_price = ev['price']
                        pause = True
                    active_events_idx += 1
                elif ev['timestamp'] < ts:
                    # Stale event? Should be sorted, so just skip
                    active_events_idx += 1
                else:
                    # Future event
                    break
            
            # B. Check Exits (TP/SL) for existing positions
            # We need current price of all held symbols
            # Only lookup prices for held symbols to save time
            held_symbols = list(portfolio.positions.keys())
            current_held_prices = {}
            
            for sym in held_symbols:
                # Lookup price in dataframe
                # Handle missing data (e.g. delisted or gaps)
                try:
                    # Use 'asof' to get nearest valid price if exact match missing
                    # But index is 15m aligned usually.
                    if ts in data_map[sym].index:
                        price = data_map[sym].loc[ts]['close']
                    else:
                        continue # Skip check if no data
                        
                    current_held_prices[sym] = price
                    pos = portfolio.positions[sym]
                    
                    if price <= pos['entry_price'] * (1 - stop_loss):
                        # SL
                        pnl = (price - pos['entry_price']) / pos['entry_price'] * pos['size']
                        portfolio.balance += pnl
                        del portfolio.positions[sym]
                        
                        portfolio.trade_history.append({
                            'Time': self._clean(ts),
                            'Symbol': sym,
                            'Action': 'SL',
                            'Price': self._clean(price),
                            'Size': self._clean(pos['size']),
                            'PnL': self._clean(pnl)
                        })
                        
                        frame_signals.append({'symbol': sym, 'action': 'SL', 'price': self._clean(price)})
                        focus_sym = sym
                        focus_price = price
                        pause = True
                    elif price >= pos['entry_price'] * (1 + take_profit):
                        # TP
                        pnl = (price - pos['entry_price']) / pos['entry_price'] * pos['size']
                        portfolio.balance += pnl
                        del portfolio.positions[sym]
                        
                        portfolio.trade_history.append({
                            'Time': self._clean(ts),
                            'Symbol': sym,
                            'Action': 'TP',
                            'Price': self._clean(price),
                            'Size': self._clean(pos['size']),
                            'PnL': self._clean(pnl)
                        })
                        
                        frame_signals.append({'symbol': sym, 'action': 'TP', 'price': self._clean(price)})
                        focus_sym = sym
                        focus_price = price
                        pause = True
                        
                except KeyError:
                    pass

            # C. Calculate Equity
            equity = portfolio.update_pnl(current_held_prices)
            
            # D. Build Frame (Snapshot)
            # Default focus is BTC if nothing happened
            if not focus_sym:
                if held_symbols:
                    focus_sym = held_symbols[0]
                    focus_price = current_held_prices.get(focus_sym, 0)
                else:
                    focus_sym = btc_key
                    focus_price = btc_price
            
            # Extract Candles for UI
            # BTC Candle
            btc_row = data_map[btc_key].loc[ts]
            btc_candle = {
                'open': float(btc_row['open']), 'high': float(btc_row['high']), 
                'low': float(btc_row['low']), 'close': float(btc_row['close'])
            }
            
            # Focus Candle
            focus_candle = None
            if focus_sym in data_map and ts in data_map[focus_sym].index:
                f_row = data_map[focus_sym].loc[ts]
                focus_candle = {
                    'open': float(f_row['open']), 'high': float(f_row['high']), 
                    'low': float(f_row['low']), 'close': float(f_row['close'])
                }
            
            replay_frames.append({
                'timestamp': ts,
                'btc_price': float(btc_price),
                'btc_candle': btc_candle,
                'equity': float(equity),
                'balance': float(portfolio.balance),
                'signals': frame_signals, # Signals are constructed with clean values usually, check?
                'positions': portfolio.positions.copy(), # Need check? Positions have entry_price
                'trade_history': portfolio.trade_history[-20:], # Already cleaned
                'focus_symbol': focus_sym,
                'focus_price': float(focus_price),
                'focus_candle': focus_candle,
                'pause_needed': pause
            })
            
        # Extract Context Data (Full History for relevant symbols)
        relevant_symbols = set()
        for f in replay_frames:
            if f['focus_symbol']: relevant_symbols.add(f['focus_symbol'])
        relevant_symbols.add(btc_key)
        
        context_data = {}
        for sym in relevant_symbols:
            if sym in data_map:
                df = data_map[sym]
                # Reindex to ensure alignment with BTC (fixes "price wrong" issue)
                # We reindex to the global BTC index we used for simulation
                # This fills missing gaps with previous values (ffill)
                df_aligned = df.reindex(global_index, method='ffill')
                
                context_data[sym] = {
                    'timestamps': (df_aligned.index.astype(int) // 10**6).tolist(), # ms
                    'open': df_aligned['open'].values.tolist(),
                    'high': df_aligned['high'].values.tolist(),
                    'low': df_aligned['low'].values.tolist(),
                    'close': df_aligned['close'].values.tolist(),
                }
                
        return {
            'frames': replay_frames,
            'context': context_data
        }

    def save_replay_to_bytes(self, frames):
        """Serialize frames to compressed bytes for transfer."""
        try:
            return gzip.compress(pickle.dumps(frames))
        except Exception as e:
            print(f"Serialization error: {e}")
            return None

    def load_replay_from_bytes(self, data):
        """Deserialize frames from compressed bytes."""
        try:
            return pickle.loads(gzip.decompress(data))
        except Exception as e:
            print(f"Deserialization error: {e}")
            return []
