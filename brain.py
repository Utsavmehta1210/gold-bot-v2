import yfinance as yf
import pandas as pd
import numpy as np
import time
import requests

def new_state():
    return {
        "last_sl_side": None,
        "last_sl_time": 0,
        "wait_fresh": False,
        "last_sweep_time_15m": 0,
        "last_bos_time_5m": 0,
        "last_signal_side": None,
        "last_signal_time": 0,
        "last_entry": 0,
    }

def get_data(ticker, interval="15m", period="5d"):
    # NAVO - Yahoo Chart API, yf.download nahi - Render par Block nahi thase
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
                time.sleep(2)
                continue
            return df
        except Exception as e:
            print(f"Data Error {ticker} {interval} try {attempt}: {e}")
            time.sleep(2)
    return None

def check_bos(df):
    if df is None or len(df) < 15:
        return None
    try:
        last_close = float(df['Close'].iloc[-1])
        prev_high = float(df['High'].iloc[-11:-1].max())
        prev_low = float(df['Low'].iloc[-11:-1].min())
        if last_close > prev_high:
            return "BULLISH"
        if last_close < prev_low:
            return "BEARISH"
    except:
        pass
    return None

def check_sweep(df):
    if df is None or len(df) < 15:
        return None, 0
    try:
        prev_low = float(df['Low'].iloc[-11:-1].min())
        prev_high = float(df['High'].iloc[-11:-1].max())
        last_low = float(df['Low'].iloc[-1])
        last_close = float(df['Close'].iloc[-1])
        last_time = df.index[-1]
        if last_low < prev_low and last_close > prev_low:
            return "BULLISH", last_time
        if float(df['High'].iloc[-1]) > prev_high and last_close < prev_high:
            return "BEARISH", last_time
    except:
        pass
    return None, 0

def check_ob(df, side):
    if df is None or len(df) < 10:
        return False
    try:
        if side == "BULLISH":
            zone_low = float(df['Low'].iloc[-15:].min())
            zone_high = zone_low * 1.01
            last_close = float(df['Close'].iloc[-1])
            return zone_low * 0.99 <= last_close <= zone_high * 1.02
        else:
            zone_high = float(df['High'].iloc[-15:].max())
            zone_low = zone_high * 0.99
            last_close = float(df['Close'].iloc[-1])
            return zone_low * 0.98 <= last_close <= zone_high * 1.01
    except:
        return False

def check_fvg(df, side):
    if df is None or len(df) < 10:
        return False
    try:
        for i in range(-10, -2):
            if side == "BULLISH":
                if float(df['Low'].iloc[i]) > float(df['High'].iloc[i-1]):
                    return True
            else:
                if float(df['High'].iloc[i]) < float(df['Low'].iloc[i-1]):
                    return True
        return False
    except:
        return False

def record_sl(state, side):
    state["last_sl_side"] = side
    state["last_sl_time"] = time.time()
    state["wait_fresh"] = True
    state["last_sweep_time_15m"] = 0
    state["last_bos_time_5m"] = 0
    print(f"⛔ SL HIT {side} - Ab Fresh Setup aave tyare j nava Trade")
    return state

def analyze(ticker, state=None):
    if state is None:
        state = new_state()

    df_1h = get_data(ticker, interval="1h", period="15d")
    df_15m = get_data(ticker, interval="15m", period="5d")
    df_5m = get_data(ticker, interval="5m", period="2d")

    if df_1h is None or df_15m is None or df_5m is None:
        print(f"Analyze fail {ticker}: data None")
        return None, state

    bias = "BULLISH" if float(df_1h['Close'].iloc[-1]) > float(df_1h['Close'].iloc[-20]) else "BEARISH"
    sweep_15m, sweep_time = check_sweep(df_15m)
    ob_15m = check_ob(df_15m, bias)
    fvg_15m = check_fvg(df_15m, bias)
    bos_5m = check_bos(df_5m)

    passed = 0
    if sweep_15m == bias:
        passed += 1
    if ob_15m:
        passed += 1
    if fvg_15m:
        passed += 1
    if bos_5m == bias:
        passed += 1

    print(f"{ticker} | Bias:{bias} Sweep:{sweep_15m} OB:{ob_15m} FVG:{fvg_15m} BOS5m:{bos_5m} Pass:{passed}/4 WaitFresh:{state['wait_fresh']}")

    if state.get("wait_fresh"):
        is_fresh = (sweep_15m == bias and bos_5m == bias and state.get("last_sl_side") != bias)
        if not is_fresh:
            print(f"⏳ {ticker} WAIT - SL pachhi Fresh Setup nathi")
            return None, state
        else:
            print(f"✅ {ticker} FRESH SETUP READY")
            state["wait_fresh"] = False

    if passed < 2:
        print(f"❌ {ticker} Filter Fail - {passed}/4")
        return None, state

    entry = float(df_5m['Close'].iloc[-1])
    if bias == "BULLISH":
        sl = float(df_5m['Low'].iloc[-5:].min())
        if sl >= entry:
            sl = entry * 0.999
        risk = entry - sl
        target = entry + (risk * 3)
        side = "LONG"
    else:
        sl = float(df_5m['High'].iloc[-5:].max())
        if sl <= entry:
            sl = entry * 1.001
        risk = sl - entry
        target = entry - (risk * 3)
        side = "SHORT"

    sl_pct = abs(entry - sl) / entry * 100
    tp_pct = abs(target - entry) / entry * 100

    if sl_pct > 1.5:
        print(f"❌ {ticker} SL moto che {sl_pct:.2f}% - Signal Skip")
        return None, state

    print(f"SIGNAL FOUND {ticker} {side} @ {entry} Pass {passed}/4")
    state["last_signal_side"] = bias
    return {
        "side": side,
        "bias": bias,
        "entry": entry,
        "sl": sl,
        "target": target,
        "sl_pct": sl_pct,
        "tp_pct": tp_pct,
        "filters": {"sweep": sweep_15m, "ob": ob_15m, "fvg": fvg_15m, "bos": bos_5m, "passed": passed}
    }, state
