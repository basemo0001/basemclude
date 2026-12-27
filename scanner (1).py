"""ماسح سكالب: السيولة والانفجار السعري - بيانات Binance Spot العامة (بدون مفاتيح)."""
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests
import streamlit as st

# رابط بيانات السوق العامة من Binance
API = "https://data-api.binance.vision/api/v3"
FRAMES = ["3m", "5m", "15m"]
TOP = 50
# عملات مستقرة وورقية نستبعدها لأنها ما تنفجر
STABLE = {
    "USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USD1", "USDE", "PYUSD",
    "RLUSD", "XUSD", "BFUSD", "EUR", "EURI", "AEUR", "U",
}


def get(path: str, **params):
    r = requests.get(f"{API}/{path}", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=600, show_spinner=False)
def top_coins() -> list:
    """أعلى العملات مقابل USDT حسب حجم تداول 24 ساعة."""
    pairs = [
        (float(t["quoteVolume"]), t["symbol"][:-4])
        for t in get("ticker/24hr")
        if t["symbol"].endswith("USDT") and t["symbol"][:-4] not in STABLE
    ]
    return [coin for _, coin in sorted(pairs, reverse=True)[:TOP]]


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


def scan_coin(coin: str, vol_x: float, buy_min: float, lookback: int, now_ms: int):
    """يفحص العملة على كل الفريمات، ويرجع None إذا تعذر الجلب."""
    try:
        res = {}
        for f in FRAMES:
            klines = get("klines", symbol=f"{coin}USDT", interval=f, limit=60)
            res[f] = analyze(klines, lookback, vol_x, buy_min, now_ms)
    except (requests.RequestException, ValueError):
        return None
    if not all(res.values()):
        return None
    main_res = res["15m"]
    return {
        "العملة": coin,
        **{f: res[f]["الإشارة"] for f in FRAMES},
        "السعر": res["3m"]["السعر"],
        "صافي السيولة 15m $": main_res["صافي السيولة $"],
        "الحجم × 5m": res["5m"]["الحجم ×"],
        "شراء % 5m": res["5m"]["شراء %"],
        "_rank": sum(r["_rank"] for r in res.values()),
    }


def main():
    st.set_page_config(page_title="ماسح السيولة", page_icon="🔥", layout="wide")
    st.title("🔥 ماسح السيولة والانفجار")
    st.write(f"أعلى {TOP} عملة USDT على Binance، على فريمات 3 و5 و15 دقيقة")

    with st.expander("الإعدادات"):
        extra = st.text_input("عملات إضافية تبي تراقبها (افصل بفاصلة)", "")
        vol_x = st.slider("الحجم أكبر من المتوسط بكم مرة", 1.2, 5.0, 2.0, 0.1)
        buy_min = st.slider("أقل نسبة شراء %", 50, 70, 65)
        lookback = st.slider("الاختراق فوق قمة آخر كم شمعة", 10, 50, 10)

    scan(extra, vol_x, buy_min, lookback)


@st.fragment(run_every=60)  # تحديث تلقائي كل دقيقة
def scan(extra, vol_x, buy_min, lookback):
    only_signals = st.toggle("اعرض اللي عليها إشارة فقط")
    if st.button("🔄 تحديث", use_container_width=True):
        st.cache_data.clear()

    try:
        coins = top_coins()
    except (requests.RequestException, ValueError) as e:
        st.error(f"تعذر جلب قائمة العملات من Binance: {e}")
        return
    added = [c.strip().upper().removesuffix("USDT") for c in extra.split(",") if c.strip()]
    coins = list(dict.fromkeys(coins + added))

    now_ms = int(time.time() * 1000)
    with st.spinner("جاري المسح..."), ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda c: scan_coin(c, vol_x, buy_min, lookback, now_ms), coins))
    st.caption("آخر تحديث: " + time.strftime("%H:%M:%S", time.gmtime(time.time() + 3 * 3600)))

    rows = [r for r in results if r]
    failed = [c for c, r in zip(coins, results) if not r]
    if rows:
        df = pd.DataFrame(rows).sort_values(["_rank", "صافي السيولة 15m $"], ascending=False)
        if only_signals:
            df = df[df["_rank"] > 0]
        if df.empty:
            st.info("ما فيه إشارات الحين.")
        else:
            st.dataframe(df.drop(columns="_rank"), hide_index=True, use_container_width=True)
    if failed:
        st.warning("تعذر جلب: " + "، ".join(failed))
    st.caption("💧 سيولة داخلة بدون اختراق، 🔥 سيولة مع اختراق. على آخر شمعة مغلقة، وليست توصية شراء.")


if __name__ == "__main__":
    main()
