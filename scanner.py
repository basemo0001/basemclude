"""ماسح سكالب: السيولة والانفجار السعري - بيانات Binance Spot العامة (بدون مفاتيح)."""
import time

import pandas as pd
import requests
import streamlit as st

# رابط بيانات السوق العامة من Binance
API = "https://data-api.binance.vision/api/v3/klines"

COINS = [
    "BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "TRX", "AVAX", "LINK",
    "DOT", "LTC", "BCH", "NEAR", "APT", "SUI", "ARB", "OP", "INJ", "PEPE",
]


@st.cache_data(ttl=20, show_spinner=False)
def fetch(symbol: str, interval: str) -> list:
    r = requests.get(
        API,
        params={"symbol": f"{symbol}USDT", "interval": interval, "limit": 60},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def analyze(klines: list, lookback: int, vol_x: float, buy_min: float, now_ms: int):
    # نعتمد على الشموع المغلقة فقط حتى لا تظهر الإشارة ثم تختفي
    closed = [k for k in klines if k[6] < now_ms]
    if len(closed) < lookback + 1:
        return None
    last, prev = closed[-1], closed[-(lookback + 1):-1]

    close, open_ = float(last[4]), float(last[1])
    quote_vol = float(last[7])      # حجم التداول بالدولار
    taker_buy = float(last[10])     # منه: شراء هجومي (بسعر السوق)
    avg_vol = sum(float(k[7]) for k in prev) / lookback
    high = max(float(k[2]) for k in prev)

    rvol = quote_vol / avg_vol if avg_vol else 0.0
    buy_pct = 100 * taker_buy / quote_vol if quote_vol else 0.0
    net_flow = 2 * taker_buy - quote_vol  # شراء هجومي ناقص بيع هجومي
    change = 100 * (close - open_) / open_

    inflow = rvol >= vol_x and buy_pct >= buy_min
    breakout = close > high

    if inflow and breakout:
        signal = "🔥 انفجار بسيولة"
    elif inflow:
        signal = "💧 سيولة داخلة"
    elif breakout:
        signal = "⚠️ اختراق ضعيف"
    else:
        signal = "—"

    # ترتيب: الإشارة أولاً ثم قوة الحجم
    rank = 2 * (inflow and breakout) + inflow + 0.5 * breakout
    return {
        "الإشارة": signal,
        "السعر": f"{close:.8g}",
        "تغير %": round(change, 2),
        "الحجم ×": round(rvol, 2),
        "شراء %": round(buy_pct, 1),
        "صافي السيولة $": round(net_flow),
        "_rank": rank,
    }


def main():
    st.set_page_config(page_title="ماسح السيولة", page_icon="🔥", layout="wide")
    st.title("🔥 ماسح السيولة والانفجار")

    interval = st.selectbox("الفريم", ["3m", "5m", "15m"], index=1)
    with st.expander("الإعدادات"):
        coins = st.text_area("العملات (افصل بفاصلة)", ",".join(COINS))
        vol_x = st.slider("الحجم أكبر من المتوسط بكم مرة", 1.2, 5.0, 2.0, 0.1)
        buy_min = st.slider("أقل نسبة شراء %", 50, 70, 55)
        lookback = st.slider("الاختراق فوق قمة آخر كم شمعة", 10, 50, 20)

    scan(interval, coins, vol_x, buy_min, lookback)


@st.fragment(run_every=30)  # تحديث تلقائي كل 30 ثانية
def scan(interval, coins, vol_x, buy_min, lookback):
    if st.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()

    symbols = [c.strip().upper().removesuffix("USDT") for c in coins.split(",") if c.strip()]
    rows, failed = [], []
    now_ms = int(time.time() * 1000)
    st.caption("آخر تحديث: " + time.strftime("%H:%M:%S", time.gmtime(time.time() + 3 * 3600)))
    with st.spinner("جاري المسح..."):
        for s in symbols:
            try:
                row = analyze(fetch(s, interval), lookback, vol_x, buy_min, now_ms)
            except (requests.RequestException, ValueError):
                row = None
            if row:
                rows.append({"العملة": s, **row})
            else:
                failed.append(s)

    if rows:
        df = pd.DataFrame(rows).sort_values(["_rank", "الحجم ×"], ascending=False)
        st.dataframe(df.drop(columns="_rank"), hide_index=True, use_container_width=True)
    if failed:
        st.warning("تعذر جلب: " + "، ".join(failed))
    st.caption("على آخر شمعة مغلقة. للتجربة على الديمو، وليست توصية شراء.")


if __name__ == "__main__":
    main()
