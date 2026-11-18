import json
import screener
from notifier import send_telegram_alert
import csv
import os
from datetime import datetime

def load_data():
    try:
        with open('portfolio.json', 'r') as file:
            data = json.load(file)
            return data.get('portfolio', []), data.get('watchlist', [])
    except Exception as e:
        print(f"❌ Fel vid inläsning av portfolio.json: {e}")
        return [], []

def log_trade(ticker, action, details):
    file_name = "trade_log.csv"
    file_exists = os.path.isfile(file_name)
    with open(file_name, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Datum", "Ticker", "Aktion", "Detaljer"])
        writer.writerow([datetime.now().strftime("%Y-%m-%d"), ticker, action, details])

def update_portfolio_json(sold_tickers, bought_tickers):
    if not sold_tickers and not bought_tickers: return
    try:
        with open('portfolio.json', 'r') as file:
            data = json.load(file)
            
        portfolio = data.get('portfolio', [])
        watchlist = data.get('watchlist', [])
        
        for ticker in sold_tickers:
            if ticker in portfolio: portfolio.remove(ticker)
            if ticker not in watchlist: watchlist.append(ticker)
                
        for ticker in bought_tickers:
            if ticker not in portfolio: portfolio.append(ticker)
                
        data['portfolio'] = portfolio
        data['watchlist'] = watchlist
        
        with open('portfolio.json', 'w') as file:
            json.dump(data, file, indent=4)
    except Exception as e:
        print(f"❌ Kunde inte uppdatera portfolio.json: {e}")

PORTFOLIO, WATCHLIST = load_data()

def run_manager():
    print("Startar portföljövervakning...")
    if not PORTFOLIO and not WATCHLIST:
        print("⚠️ Inga aktier laddades. Avbryter körning.")
        return
        
    alerts = []
    sell_count = 0
    sold_tickers = []
    bought_tickers = []
    
    # 1. Övervaka befintliga innehav
    for ticker in PORTFOLIO:
        is_sell, msg = screener.check_exit_signal(ticker)
        if is_sell:
            alerts.append(msg)
            sell_count += 1
            sold_tickers.append(ticker)
            log_trade(ticker, "SÄLJ", msg.replace("🔴 *SÄLJ:* ", ""))
            
    # 2. Leta ersättare om vi ska sälja
    if sell_count > 0:
        is_volatile, current_vix = screener.is_market_too_volatile(max_vix=30)
        
        if is_volatile:
            alerts.append(
                f"\n🛑 *KÖPSTOPP:* Marknaden är extremt volatil (VIX: {current_vix}).\n"
                f"Boten vägrar köpa nya aktier tills stormen har lagt sig."
            )
        else:
            alerts.append(f"\n🔎 *Skannar marknaden efter {sell_count} st ersättare (VIX: {current_vix})...*")
            replacements_found = 0
            
            for ticker in WATCHLIST:
                if ticker in PORTFOLIO: continue
                
                is_fund_ok, div_yield = screener.is_quality_stock(ticker)
                if is_fund_ok:
                    is_tech_ok, rsi = screener.check_entry_technicals(ticker)
                    if is_tech_ok:
                        pos = screener.calculate_position(ticker)
                        if pos:
                            alerts.append(
                                f"🟢 *KÖP:* {ticker}\n"
                                f"▸ Antal: {pos['shares']} st\n"
                                f"▸ Insats: ~{pos['capital_sek']:,} SEK\n"
                                f"▸ Data: RSI {rsi} | Yield {div_yield}%"
                            )
                            replacements_found += 1
                            bought_tickers.append(ticker)
                            
                            details = f"Antal: {pos['shares']} | Insats: {pos['capital_sek']} SEK | RSI: {rsi} | Yield: {div_yield}%"
                            log_trade(ticker, "KÖP", details)
                            
                if replacements_found >= sell_count:
                    break
                    
            if replacements_found == 0:
                alerts.append("⚠️ *Hittade inga aktier i köptrend just nu. Behåll kassan.*")
                
    # Uppdatera filen om vi handlat
    if sold_tickers or bought_tickers:
        update_portfolio_json(sold_tickers, bought_tickers)

    # 3. Skicka larm
    if alerts:
        message = "📊 *Portföljuppdatering*\n\n" + "\n".join(alerts)
        send_telegram_alert(message)
    else:
        print("✅ Inga säljsignaler. Portföljen är intakt.")

if __name__ == "__main__":
    print("🤖 GitHub Actions startar boten...")
    run_manager()
    print("✅ Körning slutförd. Stänger ner.")