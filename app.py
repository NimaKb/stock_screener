import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import datetime
from ta.momentum import RSIIndicator
import time

TICKER_MAP = {
    "CRM.TO": "CRM",   "PLTR.TO": "PLTR", "PANW.TO": "PANW",
    "TSLA.TO": "TSLA", "MSFT.TO": "MSFT", "AAPL.TO": "AAPL",
    "META.TO": "META", "NVDA.TO": "NVDA", "ANET.TO": "ANET",
    "AMZN.TO": "AMZN", "AVGO.TO": "AVGO", "GOOG.TO": "GOOGL",
    "AMD.TO":  "AMD",  "MU.TO":   "MU",
    "NFLX.TO": "NFLX", "ADBE.TO": "ADBE", "QCOM.TO": "QCOM",
    "INTC.TO": "INTC", "TXN.TO":  "TXN",  "ASML.TO": "ASML",
    "CRWD.TO": "CRWD", "CSCO.TO": "CSCO",
}


def get_expert_rating(mean_score):
    if not mean_score or mean_score == 0: return "N/A"
    if mean_score <= 1.5: return "Strong Buy"
    if mean_score <= 2.5: return "Buy"
    if mean_score <= 3.5: return "Hold"
    return "Sell"


def get_quality_grade(rev_growth, gross_margin, debt_to_equity):
    score = 0
    if rev_growth > 0.20:    score += 2
    elif rev_growth > 0.08:  score += 1
    if gross_margin > 0.60:  score += 2
    elif gross_margin > 0.35: score += 1
    if debt_to_equity < 80:   score += 2
    elif debt_to_equity < 180: score += 1
    if score >= 5: return "A"
    if score >= 3: return "B"
    return "C"


def get_strategic_score(can_ticker, us_ticker, budget_per_pick, profit_target_pct):
    try:
        time.sleep(0.3)  # avoid Yahoo Finance rate-limiting on cloud
        us_stock = yf.Ticker(us_ticker)
        can_stock = yf.Ticker(can_ticker)
        us_hist = us_stock.history(period="2y")
        can_price = can_stock.fast_info['last_price']

        if len(us_hist) < 200 or not can_price or can_price < 0.5:
            return None

        close = us_hist['Close']
        rsi = RSIIndicator(close=close, window=14).rsi().iloc[-1]
        sma_200 = close.rolling(window=200).mean().iloc[-1]
        pct_from_sma = ((close.iloc[-1] - sma_200) / sma_200) * 100

        info = us_stock.info
        fwd_pe = info.get('forwardPE', 0)
        trail_pe = info.get('trailingPE', 0)
        expert_opinion = get_expert_rating(info.get('recommendationMean'))

        rev_growth = info.get('revenueGrowth', 0) or 0
        gross_margin = info.get('grossMargins', 0) or 0
        debt_to_equity = info.get('debtToEquity', 999) or 999
        quality_grade = get_quality_grade(rev_growth, gross_margin, debt_to_equity)

        quality_bonus = min(rev_growth * 60, 15) + min(gross_margin * 15, 10)
        if debt_to_equity > 250: quality_bonus -= 10

        rsi_score = max(0, 100 - rsi)
        val_score = 100 - pct_from_sma
        pe_bonus = 15 if (0 < fwd_pe < trail_pe) else 0
        final_score = (rsi_score * 0.35) + (val_score * 0.35) + quality_bonus + pe_bonus

        ytd_data = us_hist[us_hist.index.year == datetime.now().year]
        if len(ytd_data) > 0:
            ytd_pct = ((close.iloc[-1] - ytd_data['Close'].iloc[0]) / ytd_data['Close'].iloc[0]) * 100
            ytd_str = f"{ytd_pct:+.1f}%"
        else:
            ytd_str = "N/A"

        target_price = round(can_price * (1 + profit_target_pct / 100), 2)
        buy_qty = int(budget_per_pick / can_price) if can_price > 0 else 0
        total_cost = round(buy_qty * can_price, 2)
        profit_if_hit = round(buy_qty * (target_price - can_price), 2)

        return {
            "Ticker": can_ticker,
            "Price (CAD)": round(can_price, 2),
            f"Target ({profit_target_pct}%)": target_price,
            "Rating": expert_opinion,
            "Score": round(final_score, 2),
            "RSI": round(rsi, 1),
            "vs SMA200": f"{pct_from_sma:.1f}%",
            "Fwd PE": round(fwd_pe, 1),
            "Quality": quality_grade,
            "YTD%": ytd_str,
            f"Qty (${budget_per_pick})": buy_qty,
            "Total Cost": f"${total_cost}",
            f"Profit if +{profit_target_pct}%": f"${profit_if_hit}",
        }
    except Exception as e:
        return {"_error": f"{can_ticker}: {e}"}


# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(page_title="Stock Screener", page_icon="🚀", layout="wide")
st.title("🚀 Strategic Stock Screener — CDR / Canadian")
st.caption("Analyzes US fundamentals, shows prices in CAD. Data via Yahoo Finance.")

# ── Sidebar controls ─────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")
    budget_per_pick = st.number_input("Budget per pick (CAD $)", min_value=50, max_value=50000,
                                       value=500, step=50)
    profit_target_pct = st.number_input("Profit target (%)", min_value=1, max_value=100,
                                         value=10, step=1)
    top_n = st.slider("Number of top picks to highlight", min_value=1, max_value=10, value=3)
    sort_col = st.selectbox("Sort table by", ["Score", "RSI", "vs SMA200", "YTD%", "Quality"])
    st.divider()
    run = st.button("▶ Run Screener", type="primary", use_container_width=True)
    export = st.button("💾 Export to CSV", use_container_width=True)

# ── Main area ─────────────────────────────────────────────────────────────────
if run:
    with st.spinner("Fetching live data for all tickers..."):
        results = []
        errors = []
        progress = st.progress(0)
        items = list(TICKER_MAP.items())
        for i, (ct, ut) in enumerate(items):
            r = get_strategic_score(ct, ut, budget_per_pick, profit_target_pct)
            if r and "_error" not in r:
                results.append(r)
            elif r and "_error" in r:
                errors.append(r["_error"])
            progress.progress((i + 1) / len(items))
        progress.empty()

    if errors:
        with st.expander(f"⚠️ {len(errors)} ticker(s) failed to load", expanded=not results):
            for err in errors:
                st.text(err)

    if not results:
        st.error("No data returned. Yahoo Finance may be blocking requests from this server. See the errors above for details.")
    else:
        df = pd.DataFrame(results)

        # Sort
        if sort_col == "Score":
            df = df.sort_values("Score", ascending=False)
        elif sort_col == "RSI":
            df = df.sort_values("RSI", ascending=True)
        elif sort_col == "vs SMA200":
            df["_sma_sort"] = df["vs SMA200"].str.replace("%", "").astype(float)
            df = df.sort_values("_sma_sort", ascending=True).drop(columns=["_sma_sort"])
        elif sort_col == "YTD%":
            df["_ytd_sort"] = df["YTD%"].str.replace("%", "").str.replace("+", "").apply(
                lambda x: float(x) if x != "N/A" else 0)
            df = df.sort_values("_ytd_sort", ascending=True).drop(columns=["_ytd_sort"])
        elif sort_col == "Quality":
            df = df.sort_values("Quality", ascending=True)

        df = df.reset_index(drop=True)

        # Colour helper
        def colour_ytd(val):
            if val == "N/A": return ""
            v = float(val.replace("%", "").replace("+", ""))
            return "color: green; font-weight:bold" if v >= 0 else "color: red; font-weight:bold"

        def colour_quality(val):
            return {"A": "color: green; font-weight:bold",
                    "B": "color: orange",
                    "C": "color: red"}.get(val, "")

        def colour_rsi(val):
            if val <= 35: return "color: green; font-weight:bold"
            if val >= 70: return "color: red"
            return ""

        styled = df.style \
            .map(colour_ytd, subset=["YTD%"]) \
            .map(colour_quality, subset=["Quality"]) \
            .map(colour_rsi, subset=["RSI"])

        st.subheader(f"📊 All {len(df)} Tickers — Ranked by {sort_col}")
        st.dataframe(styled, use_container_width=True, hide_index=True)

        # ── Top N picks ───────────────────────────────────────────────────────
        top_df = df.sort_values("Score", ascending=False).head(top_n).reset_index(drop=True)
        st.subheader(f"✅ Top {top_n} Picks for This Payday")

        total_deployed = 0
        total_potential_profit = 0
        cols = st.columns(top_n)
        for i, row in top_df.iterrows():
            cost = float(str(row["Total Cost"]).replace("$", ""))
            profit = float(str(row[f"Profit if +{profit_target_pct}%"]).replace("$", ""))
            total_deployed += cost
            total_potential_profit += profit
            with cols[i]:
                st.metric(label=f"#{i+1} {row['Ticker']}",
                          value=f"${row['Price (CAD)']}",
                          delta=f"Target: ${row[f'Target ({profit_target_pct})%']}" if f"Target ({profit_target_pct})%" in row else f"Target: ${row[list(row.keys())[2]]}")
                st.markdown(f"""
| | |
|---|---|
| **Rating** | {row['Rating']} |
| **Score** | {row['Score']} |
| **RSI** | {row['RSI']} |
| **vs SMA200** | {row['vs SMA200']} |
| **Quality** | {row['Quality']} |
| **YTD%** | {row['YTD%']} |
| **Qty** | {row[f'Qty (${budget_per_pick})']} shares |
| **Total Cost** | {row['Total Cost']} |
| **Potential Profit** | {row[f'Profit if +{profit_target_pct}%']} |
""")

        st.divider()
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Capital Deployed", f"${total_deployed:,.2f} CAD")
        c2.metric(f"Potential Profit (all {top_n} hits {profit_target_pct}%)", f"${total_potential_profit:,.2f} CAD")
        c3.metric("Return on Deployed Capital", f"{(total_potential_profit/total_deployed*100):.1f}%" if total_deployed > 0 else "N/A")

        # ── Export ────────────────────────────────────────────────────────────
        if export:
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("📥 Download CSV", csv, "screener_results.csv", "text/csv")

else:
    st.info("👈 Configure your settings in the sidebar, then click **▶ Run Screener**.")
