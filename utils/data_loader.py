import ccxt
import pandas as pd
import time
import os
import json
from datetime import datetime, timedelta

class DataLoader:
    def __init__(self, config_path='config.json'):
        with open(config_path, 'r') as f:
            self.config = json.load(f)
        
        self.exchange = ccxt.binance({
            'enableRateLimit': True,
            'options': {
                'defaultType': 'future',
            }
        })

    def get_all_usdt_symbols(self):
        """Fetch ALL USDT-M futures symbols"""
        try:
            self.exchange.load_markets()
            symbols = []
            for symbol in self.exchange.symbols:
                try:
                    market = self.exchange.market(symbol)
                    if market['linear'] and market['quote'] == 'USDT':
                        symbols.append(symbol)
                except Exception:
                    continue
            
            exclude = self.config['data_settings'].get('exclude_symbols', [])
            final_symbols = [s for s in symbols if s not in exclude]
            return final_symbols
        except Exception as e:
            print(f"Error fetching symbols: {e}")
            return []

    def fetch_historical_data(self, symbol):
        """Fetch data with pagination for defined days"""
        days = self.config['data_settings'].get('days_to_fetch', 90)
        timeframe = self.config['data_settings'].get('timeframe', '15m')
        
        # Calculate start time
        now = self.exchange.milliseconds()
        since = now - (days * 24 * 60 * 60 * 1000)
        
        all_ohlcv = []
        
        print(f"Fetching {symbol} since {datetime.fromtimestamp(since/1000)}...")
        
        while True:
            try:
                ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, since, limit=1000)
                if not ohlcv:
                    break
                
                all_ohlcv.extend(ohlcv)
                
                # Update since to the last timestamp + 1 candle duration
                last_ts = ohlcv[-1][0]
                since = last_ts + 1 
                
                # Check if we reached current time
                if last_ts >= now:
                    break
                    
                # Small sleep to be safe with rate limits (ccxt enableRateLimit handles mostly)
                # time.sleep(0.1) 
                
                # Optimization: If we got fewer than requested, we are likely at the end
                if len(ohlcv) < 1000:
                    break
                    
            except Exception as e:
                print(f"Error fetching chunk for {symbol}: {e}")
                break
        
        if not all_ohlcv:
            return pd.DataFrame()
            
        df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        
        # Drop duplicates just in case
        df = df.drop_duplicates(subset=['timestamp']).reset_index(drop=True)
        return df

    def save_to_cache(self, df, symbol):
        safe_symbol = symbol.replace('/', '_')
        if not os.path.exists('data'):
            os.makedirs('data')
        path = f"data/{safe_symbol}_{self.config['data_settings']['timeframe']}.csv"
        df.to_csv(path, index=False)
        return path

if __name__ == "__main__":
    loader = DataLoader()
    
    # Check config mode
    if loader.config['data_settings'].get('fetch_all_symbols', False):
        symbols = loader.get_all_usdt_symbols()
        print(f"Found {len(symbols)} symbols. Downloading ALL (this may take time)...")
    else:
        # Fallback to hardcoded list for testing if needed
        symbols = ['SOL/USDT', 'DOGE/USDT'] 
        
    # For demonstration/testing, let's just do top 3 to avoid blocking user too long
    # In production/full run, remove the slice
    print("DEMO MODE: Limiting to first 3 symbols for speed.")
    for sym in symbols[:3]:
        df = loader.fetch_historical_data(sym)
        if not df.empty:
            loader.save_to_cache(df, sym)
            print(f"Saved {sym}: {len(df)} candles")
