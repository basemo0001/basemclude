import streamlit as st
import ccxt
import pandas as pd

st.set_page_config(page_title="ماسح الفرص", layout="wide")
st.title("ماسح الفرص")

default = "BTC/USDT,ETH/USDT,SOL/USDT,BNB/USDT,XRP/USDT,DOGE/USDT,ADA/USDT,AVAX/USDT,LINK/USDT,TON/USDT"
coins = st.sidebar.text_area("العملات", default).replace("\n", "").split(",")
tf = st.sidebar.selectbox("الفريم", ["1m", "5m"])
n = st.sidebar.slider("عدد الشموع للحركة", 3, 20, 5)
min_move = st.sidebar.slider("أقل حركة %", 0.05, 2.0, 0.3)
min_vol = st.sidebar.slider("ضعف الحجم", 1.0, 5.0, 2.0)

if st.button("افحص الآن"):
    ex = ccxt.binance()
    rows = []
    for c in coins:
        c = c.strip()
        try:
            d = pd.DataFrame(ex.fetch_ohlcv(c, tf, limit=60),
                             columns=["t", "o", "h", "l", "c", "v"])
            move = (d.c.iloc[-1] / d.c.iloc[-n - 1] - 1) * 100
            vr = d.v.iloc[-n:].mean() / d.v.iloc[:-n].mean()
            if abs(move) >= min_move and vr >= min_vol:
                rows.append({"العملة": c,
                             "الاتجاه": "شراء" if move > 0 else "بيع",
                             "الحركة %": round(move, 2),
                             "الحجم x": round(vr, 1),
                             "المدة": "دقيقتين"})
        except Exception as e:
            st.warning(f"{c}: {e}")
    if rows:
        df = pd.DataFrame(rows)
        st.dataframe(df.sort_values("الحركة %", key=abs, ascending=False))
    else:
        st.info("ما في فرص الحين")
