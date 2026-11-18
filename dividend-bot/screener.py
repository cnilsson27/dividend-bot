import os
import requests
import pandas as pd
import pandas_ta as ta
import math
from dotenv import load_dotenv

load_dotenv()
FMP_API_KEY = os.getenv("FMP_API_KEY")

def get_fmp_data(endpoint, ticker):
    if not FMP_API_KEY:
        raise ValueError("Saknar FMP_API_KEY.")
    url = f"https://financialmodelingprep.com/api/v3/{endpoint}/{ticker}?apikey={FMP_API_KEY}"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"API-fel för {ticker}: {e}")
        return None

def is_market_too_volatile(max_vix=30):
    try:
        quote = get_fmp_data("quote", "^VIX")
        if not quote: return False, 0.0
        current_vix = quote[0].get("price", 0.0)
        return (current_vix >= max_vix), current_vix
    except Exception:
        return False, 0.0

def is_quality_stock(ticker):
    data = get_fmp_data("key-metrics-ttm", ticker)
    if not data: return False, 0
    
    metrics = data[0]
    payout = metrics.get("payoutRatioTTM", 1.0)
    div_yield = metrics.get("dividendYieldPercentageTTM", 0)
    
    profile = get_fmp_data("profile", ticker)
    sector = profile[0].get("sector", "") if profile else ""
    
    if div_yield < 4.0: return False, 0
    if sector != "Real Estate" and payout > 0.75: return False, 0
    return True, round(div_yield, 2)

def check_entry_technicals(ticker):
    data = get_fmp_data("historical-price-full", ticker)
    if not data or "historical" not in data: return False, 0
    
    df = pd.DataFrame(data["historical"])
    df = df.iloc[::-1].reset_index(drop=True)
    if len(df) < 200: return False, 0
        
    df['Close'] = df['close']
    df.ta.rsi(length=14, append=True)
    df.ta.sma(length=200, append=True)
    df.ta.macd(fast=12, slow=26, signal=9, append=True)
    
    close = df['Close'].iloc[-1]
    rsi = df['RSI_14'].iloc[-1]
    sma = df['SMA_200'].iloc[-1]
    macd = df['MACD_12_26_9'].iloc[-1]
    signal = df['MACDs_12_26_9'].iloc[-1]
    
    if close > sma and macd > signal and rsi < 60:
        return True, round(rsi, 1)
    return False, 0

def check_exit_signal(ticker):
    data = get_fmp_data("historical-price-full", ticker)
    if not data or "historical" not in data: return False, ""
    
    df = pd.DataFrame(data["historical"])
    df = df.iloc[::-1].reset_index(drop=True)
    if len(df) < 200: return False, ""
    
    df['Close'] = df['close']
    df.ta.sma(length=200, append=True)
    
    close = df['Close'].iloc[-1]
    sma = df['SMA_200'].iloc[-1]
    
    if close < sma:
        drop = ((sma - close) / sma) * 100
        return True, f"🔴 *SÄLJ:* {ticker} (Kurs {close:.2f} under SMA200. Fall: -{drop:.1f}%)"
    return False, ""

def calculate_position(ticker, target_monthly_sek=1000, usd_to_sek=10.5):
    metrics = get_fmp_data("key-metrics-ttm", ticker)
    quote = get_fmp_data("quote", ticker)
    if not metrics or not quote: return None
    
    annual_dps = metrics[0].get("dividendPerShareTTM")
    price = quote[0].get("price")
    if not annual_dps or not price: return None
    
    target_gross_sek = (target_monthly_sek * 12) / 0.85
    target_gross_usd = target_gross_sek / usd_to_sek
    shares = math.ceil(target_gross_usd / annual_dps)
    capital_sek = int(shares * price * usd_to_sek)
    
    return {"shares": shares, "capital_sek": capital_sek}