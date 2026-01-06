import ccxt
import pandas as pd
import os
import time
from datetime import datetime, timedelta

# 配置
TIMEFRAME = "15m"
DAYS = 90
DATA_DIR = "data_fresh"

def fetch_data():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'} # Use futures markets
    })
    
    print("Loading markets...")
    markets = exchange.load_markets()
    
    # Filter for USDT Futures
    symbols = [
        symbol for symbol, market in markets.items()
        if market.get('linear') and market.get('quote') == 'USDT' and market.get('active')
    ]
    
    print(f"Found {len(symbols)} active USDT futures pairs.")
    
    # Calculate start time
    start_time = datetime.utcnow() - timedelta(days=DAYS)
    since = exchange.parse8601(start_time.isoformat())
    
    for i, symbol in enumerate(symbols):
        print(f"[{i+1}/{len(symbols)}] Fetching {symbol}...")
        
        # Check if file already exists and is recent (optional optimization)
        filename = symbol.replace('/', '_').replace(':', '_') + ".csv"
        filepath = os.path.join(DATA_DIR, filename)
        
        all_candles = []
        current_since = since
        
        try:
            while True:
                candles = exchange.fetch_ohlcv(symbol, TIMEFRAME, since=current_since, limit=1000)
                if not candles:
                    break
                    
                all_candles.extend(candles)
                current_since = candles[-1][0] + 1 # Move to next timestamp
                
                # Check if we reached now
                if len(candles) < 1000:
                    break
                    
                time.sleep(0.1) # Rate limit
                
            # Save
            if all_candles:
                df = pd.DataFrame(all_candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df.to_csv(filepath, index=False)
                print(f"  Saved {len(df)} candles to {filepath}")
            else:
                print(f"  No data found for {symbol}")
                
        except Exception as e:
            print(f"  Error fetching {symbol}: {e}")
            
        time.sleep(0.1) # Be nice to the API

if __name__ == "__main__":
    fetch_data()
