import ccxt

exchange = ccxt.binance()
markets = exchange.load_markets()

count = 0
for symbol, market in markets.items():
    if market.get('linear') and market.get('quote') == 'USDT':
        print(f"Symbol: {symbol}, ID: {market.get('id')}, Linear: {market.get('linear')}")
        count += 1
        if count > 5:
            break
