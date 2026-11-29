import yfinance as yf
import pandas as pd
import numpy as np
import time

# ===== STATE - SL PACHHI FRESH SETUP MATE =====
# Isko bot.py me ek baar bana ke har baar pass karna
# state = {"last_sl_side": None, "last_sl_time": 0, "wait_fresh": False, "last_sweep_bar": None, "last_signal_side": None}
def new_state():
    return {
        "last_sl_side": None,
        "last_sl_time": 0,
        "wait_fresh": False,
        "last_sweep_time_15m": 0,
        "last_bos_time_5m": 0,
        "last_signal_side": None,
    }

def get_data(ticker, interval="15m", period="5d"):
    try:
        df = yf.download(ticker, interval=interval, period=period, progress=False, auto_adjust=True)
        if df is None or len(df) < 20:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        for col in ['Close', 'High', 'Low', 'Open', 'Volume']:
            if col in df.columns and isinstance(df[col], pd.DataFrame):
                df[col] = df[col].iloc[:, 0]
        df = df.dropna()
        if len(df) < 15:
            return None
        return df
    except Exception as e:
        print(f"Data Error {ticker}: {e}")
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
    # 15m Sweep: Pehla Low tode, pachi Upar Close - Liquidity Sweep + Reclaim
    # Upar wala: Pehla High tode, pachi Niche Close
    if df is None or len(df) < 15:
        return None, 0
    try:
        prev_low = float(df['Low'].iloc[-11:-1].min())
        prev_high = float(df['High'].iloc[-11:-1].max())
        last_low = float(df['Low'].iloc[-1])
        last_close = float(df['Close'].iloc[-1])
        last_time = df.index[-1]
        # Bullish Sweep - Niche Sweep
        if last_low < prev_low and last_close > prev_low:
            return "BULLISH", last_time
        # Bearish Sweep - Upar Sweep
        if float(df['High'].iloc[-1]) > prev_high and last_close < prev_high:
            return "BEARISH", last_time
    except:
        pass
    return None, 0

def check_ob(df, side):
    # OB = Last Impulse Candle no Low/High Zone - Simplify: Last 5 candle me Sweep Level ni najik Close
    if df is None or len(df) < 10:
        return False
    try:
        if side == "BULLISH":
            # Price Demand Zone ma che? - Last 10 Low ni najik
            zone_low = float(df['Low'].iloc[-10:].min())
            zone_high = zone_low * 1.003  # 0.3% Zone
            last_close = float(df['Close'].iloc[-1])
            return zone_low <= last_close <= zone_high * 1.01
        else:
            zone_high = float(df['High'].iloc[-10:].max())
            zone_low = zone_high * 0.997
            last_close = float(df['Close'].iloc[-1])
            return zone_low * 0.99 <= last_close <= zone_high
    except:
        return False

def check_fvg(df, side):
    # FVG: Vachhe ni Candle Gap chhodi gayi hoy
    if df is None or len(df) < 5:
        return False
    try:
        # Bullish FVG: Low[1] > High[2]
        if side == "BULLISH":
            return float(df['Low'].iloc[-2]) > float(df['High'].iloc[-3])
        else:
            return float(df['High'].iloc[-2]) < float(df['Low'].iloc[-3])
    except:
        return False

def record_sl(state, side):
    # Jab bot.py me SL HIT ho, to isko call karna - Bhadha Trade Ruki Jase
    state["last_sl_side"] = side
    state["last_sl_time"] = time.time()
    state["wait_fresh"] = True
    state["last_sweep_time_15m"] = 0
    state["last_bos_time_5m"] = 0
    print(f"⛔ SL HIT {side} - Ab Fresh Setup aave tyare j nava Trade - Time nahi, Setup")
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

    # ===== 1. BIAS 1H - KABHI BADALVU NAHI - Sweep/BOS thi Bias na badlay =====
    bias = "BULLISH" if float(df_1h['Close'].iloc[-1]) > float(df_1h['Close'].iloc[-20]) else "BEARISH"

    # ===== 2. 15m SWEEP - NAVO JOIYE =====
    sweep_15m, sweep_time = check_sweep(df_15m)

    # ===== 3. 15m OB + 4. 15m FVG =====
    # OB / FVG ne Bias mujab check kar - Bias BULLISH hoy to Bullish OB/FVG j joie
    ob_15m = check_ob(df_15m, bias)
    fvg_15m = check_fvg(df_15m, bias)

    # ===== 5. 5m BOS =====
    bos_5m = check_bos(df_5m)

    # ===== FILTER COUNT - GOLD V2 JE VU =====
    # Bias to pehle se che, baki 4 check kar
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

    # ===== FRESH SETUP LOGIC - SL PACHHI - TIME NAHI =====
    if state.get("wait_fresh"):
        # SL pachhi NAVA Sweep + NAVA BOS joie - Juna Sweep par Trade nahi
        # Sweep Time SL Time pachhi no hovo joie - Yfinance me time compare karva mate
        # Simple: Sweep ane BOS banne Bias sathe male, ane Pachhla Signal thi Ulta hoy to j Fresh
        is_fresh = (sweep_15m == bias and bos_5m == bias and state.get("last_sl_side") != bias)
        # Jo SL LONG no hato, to have BULLISH j nava Setup nahi - BEARISH j Fresh
        # Jo SL SHORT no hato, to have BEARISH j nava Setup nahi
        if not is_fresh:
            print(f"⏳ {ticker} WAIT - SL pachhi Fresh Setup nathi - Juna Sweep par Trade nahi")
            return None, state
        else:
            print(f"✅ {ticker} FRESH SETUP READY - SL pachhi Nava Sweep + Nava BOS")
            state["wait_fresh"] = False

    # ===== MODE LOOSE - 3/4 PASS TO SIGNAL - STRONG MATE 4/4 =====
    # LOOSE: 3 pass joie. Agar 3 nathi to Signal nahi - Bias ne jabardasti na badlay
    if passed < 3:
        print(f"❌ {ticker} Filter Fail - {passed}/4 - Signal nahi")
        return None, state

    # ===== SAME SIDE DOBARA NAHI - Ek LONG pachhi bijo LONG nahi, jyare sudhi SL/TP na lage =====
    if state.get("last_signal_side") == bias:
        # Pehla wala Trade chalu che, bija ni jarur nathi
        # Isko bot.py me trade_active check karke handle karna
        pass

    entry = float(df_5m['Close'].iloc[-1])
    if bias == "BULLISH":
        sl = float(df_5m['Low'].iloc[-10:].min())
        if sl >= entry:
            sl = entry * 0.999
        risk = entry - sl
        target = entry + (risk * 3)
        side = "LONG"
    else:
        sl = float(df_5m['High'].iloc[-10:].max())
        if sl <= entry:
            sl = entry * 1.001
        risk = sl - entry
        target = entry - (risk * 3)
        side = "SHORT"

    sl_pct = abs(entry - sl) / entry * 100
    tp_pct = abs(target - entry) / entry * 100

    # Agar SL bahu moto che to Signal na aap - SL ne jabardasti 1.5% na kar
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
