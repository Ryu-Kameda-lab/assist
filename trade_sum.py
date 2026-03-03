# app.py
import streamlit as st

st.set_page_config(page_title="Perp PnL & Liquidation (Est)", layout="centered")

st.title("USDT無限先物：損益 & 清算価格（概算）")
st.caption("※概算：取引所固有の清算ロジック（段階MMR、手数料、資金調達、保険基金等）は未反映。危険域の目安用。")

def liquidation_price_est(side: str, entry: float, qty: float, margin: float, mmr: float) -> float:
    if qty <= 0 or entry <= 0:
        return float("nan")
    if not (0 <= mmr < 1):
        return float("nan")

    if side == "Long":
        # margin + qty*(P-entry) = mmr*qty*P  ->  P=(entry - margin/qty)/(1-mmr)
        denom = 1.0 - mmr
        return (entry - (margin / qty)) / denom if denom != 0 else float("inf")
    else:
        # margin + qty*(entry-P) = mmr*qty*P  ->  P=(entry + margin/qty)/(1+mmr)
        denom = 1.0 + mmr
        return (entry + (margin / qty)) / denom if denom != 0 else float("inf")

def pnl_usdt(side: str, entry: float, qty: float, move_pct: float) -> float:
    price = entry * (1 + move_pct / 100.0)
    if side == "Long":
        return qty * (price - entry)
    else:
        return qty * (entry - price)

def move_pct_for_pnl(side: str, entry: float, qty: float, target_pnl: float) -> float:
    if qty == 0 or entry == 0:
        return 0.0
    if side == "Long":
        price = entry + target_pnl / qty
    else:
        price = entry - target_pnl / qty
    return (price / entry - 1) * 100.0

with st.sidebar:
    st.header("入力")

    side = st.radio("方向", ["Long", "Short"], horizontal=True)
    entry = st.number_input("エントリー価格 [USDT]", min_value=0.0, value=65000.0, step=10.0, format="%.4f")

    st.subheader("建玉サイズ")
    pos_mode = st.radio("入力方法", ["枚数 (qty)", "名目 (USDT)"], horizontal=True)

    if pos_mode == "枚数 (qty)":
        qty = st.number_input("枚数 [qty]", min_value=0.0, value=0.01, step=0.001, format="%.8f")
        notional = qty * entry
    else:
        notional = st.number_input("名目 [USDT]", min_value=0.0, value=500.0, step=10.0, format="%.4f")
        qty = (notional / entry) if entry > 0 else 0.0

    st.subheader("証拠金")
    margin_mode = st.radio("入力方法 ", ["証拠金 (USDT)", "レバレッジ (x)"], horizontal=True)

    if margin_mode == "証拠金 (USDT)":
        margin = st.number_input("証拠金 [USDT]", min_value=0.0, value=50.0, step=1.0, format="%.4f")
        leverage = (notional / margin) if margin > 0 else float("inf")
    else:
        leverage = st.number_input("レバレッジ [x]", min_value=0.01, value=10.0, step=0.5, format="%.2f")
        margin = (notional / leverage) if leverage > 0 else 0.0

    st.subheader("清算（概算）")
    mmr_pct = st.number_input("維持証拠金率 MMR [%]（例: 0.5）", min_value=0.0, value=0.5, step=0.05, format="%.4f")
    mmr = mmr_pct / 100.0

    st.subheader("JPY換算（任意）")
    usdtjpy = st.number_input("USDT/JPY（空でもOK）", min_value=0.0, value=0.0, step=0.5, format="%.2f")

st.divider()

# Summary
col1, col2, col3 = st.columns(3)
col1.metric("名目 (USDT)", f"{notional:,.4f}")
col2.metric("証拠金 (USDT)", f"{margin:,.4f}")
col3.metric("実効レバ (x)", f"{leverage:,.2f}" if leverage != float("inf") else "∞")

liq = liquidation_price_est(side, entry, qty, margin, mmr)
dist_pct = (liq / entry - 1) * 100.0 if entry > 0 else 0.0

c1, c2 = st.columns(2)
c1.metric("清算価格（概算）[USDT]", "—" if liq != liq else f"{liq:,.4f}")  # NaN check
c2.metric("清算までの距離（Entry比）", "—" if liq != liq else f"{dist_pct:,.4f}%")

st.info("清算価格が現実よりも甘く/辛く出ることがあります。特に手数料・資金調達・段階MMR・マーク価格の仕様でズレます。")

st.subheader("損益計算")

tab1, tab2 = st.tabs(["価格変動(%) → 損益", "損益 → 必要な価格変動(%)"])

with tab1:
    move_pct = st.number_input("価格変動 [%]（例: 0.8 / -1.2）", value=0.8, step=0.1, format="%.4f")
    pnl = pnl_usdt(side, entry, qty, move_pct)
    st.write(f"**損益:** {pnl:,.4f} USDT")
    if usdtjpy > 0:
        st.write(f"**損益（円概算）:** {pnl * usdtjpy:,.0f} 円")

with tab2:
    target_pnl = st.number_input("目標損益 [USDT]（例: 15 / -20）", value=15.0, step=1.0, format="%.4f")
    need_move = move_pct_for_pnl(side, entry, qty, target_pnl)
    st.write(f"**必要な価格変動:** {need_move:.4f}%")
    if usdtjpy > 0:
        st.write(f"**損益（円概算）:** {target_pnl * usdtjpy:,.0f} 円")

st.subheader("補助（参考）")
# PnL at liquidation (should be around -margin*(1 - something), but due to model, show equity check)
if liq == liq and entry > 0 and qty > 0:
    # show equity vs maintenance at liq
    if side == "Long":
        unreal = qty * (liq - entry)
    else:
        unreal = qty * (entry - liq)
    equity = margin + unreal
    maint = mmr * qty * liq
    st.write(f"- 清算価格時の概算：**Equity = {equity:,.4f} USDT** / **Maintenance = {maint:,.4f} USDT**（この2つが近いほど“清算条件”に近い）")