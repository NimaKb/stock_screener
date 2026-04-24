import yfinance as yf
import pandas as pd
from datetime import datetime
from ta.momentum import RSIIndicator
from tabulate import tabulate

# Mapping high-quality US Tech to Canadian CDRs (.TO)
# Core: Original 14 | Added: NASDAQ 100 semis, chip equipment, AI cloud
TICKER_MAP = {
    # Original core
    "CRM.TO": "CRM",   "PLTR.TO": "PLTR", "PANW.TO": "PANW",
    "TSLA.TO": "TSLA", "MSFT.TO": "MSFT", "AAPL.TO": "AAPL",
    "META.TO": "META", "NVDA.TO": "NVDA", "ANET.TO": "ANET",
    "AMZN.TO": "AMZN", "AVGO.TO": "AVGO", "GOOG.TO": "GOOGL",
    "AMD.TO": "AMD",   "MU.TO":   "MU",
    # NASDAQ 100 additions
    "NFLX.TO": "NFLX", "ADBE.TO": "ADBE", "QCOM.TO": "QCOM",
    "INTC.TO": "INTC", "TXN.TO":  "TXN",  "ASML.TO": "ASML",
    # Quality AI/Cloud mid-caps (KLAC/LRCX excluded — no CDR on TSX)
    "CRWD.TO": "CRWD",
    # ORCL.NE / NOW.NE / MRVL.NE excluded — these are unrelated Canadian companies,
    # not CDRs of Oracle/ServiceNow/Marvell (confirmed via Yahoo Finance longName check)
    "CSCO.TO": "CSCO",
}


def get_expert_rating(mean_score):
    if not mean_score or mean_score == 0: return "N/A"
    if mean_score <= 1.5: return "Strong Buy"
    if mean_score <= 2.5: return "Buy"
    if mean_score <= 3.5: return "Hold"
    return "Sell"


def get_quality_grade(rev_growth, gross_margin, debt_to_equity):
    """Grade A/B/C based on revenue growth, margin quality, and debt health."""
    score = 0
    if rev_growth > 0.20:   score += 2
    elif rev_growth > 0.08: score += 1
    if gross_margin > 0.60:  score += 2
    elif gross_margin > 0.35: score += 1
    if debt_to_equity < 80:   score += 2
    elif debt_to_equity < 180: score += 1
    if score >= 5: return "A"
    if score >= 3: return "B"
    return "C"


def get_strategic_score(can_ticker, us_ticker):
    try:
        us_stock = yf.Ticker(us_ticker)
        can_stock = yf.Ticker(can_ticker)
        us_hist = us_stock.history(period="2y")
        can_price = can_stock.fast_info['last_price']

        if len(us_hist) < 200: return None

        # Technical Indicators (US Data)
        close = us_hist['Close']
        rsi = RSIIndicator(close=close, window=14).rsi().iloc[-1]
        sma_200 = close.rolling(window=200).mean().iloc[-1]
        pct_from_sma = ((close.iloc[-1] - sma_200) / sma_200) * 100

        # Fundamentals & Analyst Sentiment (US Data)
        info = us_stock.info
        fwd_pe = info.get('forwardPE', 0)
        trail_pe = info.get('trailingPE', 0)
        expert_opinion = get_expert_rating(info.get('recommendationMean'))

        # Quality Fundamentals
        rev_growth = info.get('revenueGrowth', 0) or 0
        gross_margin = info.get('grossMargins', 0) or 0
        debt_to_equity = info.get('debtToEquity', 999) or 999
        quality_grade = get_quality_grade(rev_growth, gross_margin, debt_to_equity)

        # Quality bonus: rewards strong growth + margins + healthy debt (max ~25 pts)
        quality_bonus = min(rev_growth * 60, 15) + min(gross_margin * 15, 10)
        if debt_to_equity > 250: quality_bonus -= 10

        # Scoring Logic
        rsi_score = max(0, 100 - rsi)
        val_score = 100 - pct_from_sma
        pe_bonus = 15 if (0 < fwd_pe < trail_pe) else 0
        final_score = (rsi_score * 0.35) + (val_score * 0.35) + quality_bonus + pe_bonus

        # YTD Performance (US Data)
        ytd_data = us_hist[us_hist.index.year == datetime.now().year]
        if len(ytd_data) > 0:
            ytd_start_price = ytd_data['Close'].iloc[0]
            ytd_pct = ((close.iloc[-1] - ytd_start_price) / ytd_start_price) * 100
            ytd_str = f"{ytd_pct:+.1f}%"
        else:
            ytd_str = "N/A"

        # 10% Profit Target and Unit Calculation
        target_price = can_price * 1.10
        buy_qty = int(500 / can_price) if can_price > 0 else 0

        return [
            can_ticker,
            f"{can_price:.2f}",
            f"{target_price:.2f}",
            expert_opinion,
            round(final_score, 2),
            round(rsi, 1),
            f"{pct_from_sma:.1f}%",
            round(fwd_pe, 1),
            quality_grade,
            ytd_str,
            buy_qty
        ]
    except:
        return None


def main():
    print("\n--- 🚀 STRATEGIC SCREENER: BUYING & 10% TARGETS (CAD) ---")

    # Headers for the full table
    headers = ["Ticker", "Price CAD", "Target ($)", "Rating", "Score", "RSI", "vs SMA", "Fwd PE", "Quality", "YTD%", "Qty ($500)"]

    results = [get_strategic_score(ct, ut) for ct, ut in TICKER_MAP.items()]

    # Sort results by Score (index 4)
    data = sorted([r for r in results if r], key=lambda x: x[4], reverse=True)

    # Print the full table with alignment fixed (no stars)
    print(tabulate(data, headers=headers, tablefmt="presto", stralign="left", numalign="left"))

    # Bottom Summary Action Plan (top 3 picks)
    top1, top2, top3 = data[0], data[1], data[2]

    print(f"\n✅ ACTION FOR THIS PAYDAY:")
    print(f"1. Buy {top1[10]} shares of {top1[0]} @ ${top1[1]}  |  Target: ${top1[2]}  |  Quality: {top1[8]}  |  YTD: {top1[9]}")
    print(f"2. Buy {top2[10]} shares of {top2[0]} @ ${top2[1]}  |  Target: ${top2[2]}  |  Quality: {top2[8]}  |  YTD: {top2[9]}")
    print(f"3. Buy {top3[10]} shares of {top3[0]} @ ${top3[1]}  |  Target: ${top3[2]}  |  Quality: {top3[8]}  |  YTD: {top3[9]}")


if __name__ == "__main__":
    main()
