import requests
import pandas as pd

def get_data(ticker, interval="15m", period="5d"):
    # Interval map - Yahoo API mate
    interval_map = {"1h": "60m", "15m": "15m", "5m": "5m", "1m": "1m"}
    y_interval = interval_map.get(interval, interval)
    range_map = {"15d": "15d", "5d": "5d", "2d": "2d", "1d": "1d"}
    y_range = range_map.get(period, "5d")

    for attempt in range(3):
        try:
            sym = ticker.replace("^", "%5E").replace("=", "%3D")
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval={y_interval}&range={y_range}"
            headers = {"User-Agent": "Mozilla/5.0"}
            r = requests.get(url, headers=headers, timeout=15)
            data = r.json()['chart']['result'][0]
            timestamps = data['timestamp']
            quote = data['indicators']['quote'][0]
            df = pd.DataFrame({
                'Open': quote['open'],
                'High': quote['high'],
                'Low': quote['low'],
                'Close': quote['close'],
                'Volume': quote['volume']
            }, index=pd.to_datetime(timestamps, unit='s'))
            df = df.dropna()
            if len(df) < 15:
                print(f"Data chhotu {ticker} {interval} len {len(df)}")
                return None
            return df
        except Exception as e:
            print(f"Data Error {ticker} {interval} try {attempt}: {e}")
            import time
            time.sleep(2)
    return None
