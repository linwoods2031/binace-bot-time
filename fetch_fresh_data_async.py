import ccxt.async_support as ccxt
import pandas as pd
import os
import asyncio
from datetime import datetime, timedelta

# 配置
TIMEFRAME = "15m"
DAYS = 90
DATA_DIR = "data_fresh"
CONCURRENCY = 10  # Limit concurrent requests to avoid rate limits

async def fetch_ohlcv_symbol(exchange, symbol, since, semaphore):
    async with semaphore:
        filename = symbol.replace('/', '_').replace(':', '_') + ".csv"
        filepath = os.path.join(DATA_DIR, filename)
        
        # Optional: Skip if exists (for restartability)
        # if os.path.exists(filepath):
        #     print(f"Skipping {symbol}, already exists.")
        #     return

        print(f"Fetching {symbol}...")
        all_candles = []
        current_since = since
        
        try:
            while True:
                candles = await exchange.fetch_ohlcv(symbol, TIMEFRAME, since=current_since, limit=1000)
                if not candles:
                    break
                    
                all_candles.extend(candles)
                current_since = candles[-1][0] + 1
                
                if len(candles) < 1000:
                    break
                
                # Small delay to be nice inside the loop if fetching many pages
                await asyncio.sleep(0.05) 

            if all_candles:
                df = pd.DataFrame(all_candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df.to_csv(filepath, index=False)
                print(f"Saved {len(df)} candles for {symbol}")
            else:
                print(f"No data for {symbol}")
                
        except Exception as e:
            print(f"Error fetching {symbol}: {e}")

async def main():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'}
    })
    
    try:
        print("Loading markets...")
        markets = await exchange.load_markets()
        
        symbols = [
            symbol for symbol, market in markets.items()
            if market.get('linear') and market.get('quote') == 'USDT' and market.get('active')
        ]
        
        print(f"Found {len(symbols)} active USDT futures pairs.")
        
        start_time = datetime.utcnow() - timedelta(days=DAYS)
        since = exchange.parse8601(start_time.isoformat())
        
        semaphore = asyncio.Semaphore(CONCURRENCY)
        tasks = [fetch_ohlcv_symbol(exchange, symbol, since, semaphore) for symbol in symbols]
        
        await asyncio.gather(*tasks)
        
    finally:
        await exchange.close()

if __name__ == "__main__":
    asyncio.run(main())
