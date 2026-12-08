# -*- coding: utf-8 -*-
"""
SLY | ALPHA IN (TradingView) + MACD  (Streamlit · Cripto KuCoin)

Calcula EXACTAMENTE lo que tu Pine "SLY - RSI PRO: Institutional Momentum" marca como ALPHA IN:
  RSI(14) -> suavizado DEMA(5) -> cruza 50 al alza  Y  volumen con Z-score(20) > 1.5
y, en cada alerta, te dice si el MACD PRO (DEMA 12/26/9) viene subiendo y si esta bajo o sobre 0.
Temporalidades: 1D · 12H · 4H · 1H. Sin parametros que completar: todo viene de tu Pine.
Informacion educativa, no es recomendacion de inversion.
"""
import time
import zlib

import numpy as np
import pandas as pd
import streamlit as st

try:
    import ccxt
except Exception:  # sin ccxt solo funciona el modo demo
    ccxt = None

# ─────────────────────────────────────────────
# SECTORES (los de tu monitor cripto)
# ─────────────────────────────────────────────
CRYPTO_SECTORS = {
    "LEADER": ["BTC/USDT", "ETH/USDT"],
    "LAYER 1": ["SOL/USDT", "ADA/USDT", "DOT/USDT", "AVAX/USDT", "MATIC/USDT", "NEAR/USDT", "FTM/USDT", "ALGO/USDT"],
    "DEFI/L2": ["ARB/USDT", "OP/USDT", "LINK/USDT", "UNI/USDT", "AAVE/USDT", "LDO/USDT"],
    "AI/DEPIN": ["RNDR/USDT", "FET/USDT", "FIL/USDT", "THETA/USDT"],
    "MEMES": ["DOGE/USDT", "SHIB/USDT", "PEPE/USDT", "BONK/USDT", "FLOKI/USDT"],
    "EXCHANGE": ["BNB/USDT", "KCS/USDT", "OKB/USDT"],
}


def get_crypto_sector(sym):
    for sector, members in CRYPTO_SECTORS.items():
        if sym.upper() in members:
            return sector
    return "ALTCOINS / OTROS"


# ─────────────────────────────────────────────
# TEMPORALIDADES (KuCoin las entrega nativas)
# ─────────────────────────────────────────────
TF_MAP = {"1D": {"code": "1d", "hours": 24}, "12H": {"code": "12h", "hours": 12},
          "4H": {"code": "4h", "hours": 4}, "1H": {"code": "1h", "hours": 1}}
TF_ORDER = ["1D", "12H", "4H", "1H"]
LIMIT = 1000  # maximo de velas que entrega KuCoin por pedido

CSS = """
<style>
    .stApp { background-color: #FFFFFF; color: #1C1E21; }
    .stDataFrame { font-size: 11px; font-family: 'Roboto Mono', monospace; }
    h1 { color: #E65100; font-weight: 800; border-bottom: 3px solid #E65100; }
    .stProgress > div > div > div > div { background-color: #E65100; }
    .sector-box { background-color: #FFF3E0; padding: 15px; border-radius: 8px; border-left: 5px solid #E65100; margin-bottom: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.05); }
    .sector-title { font-weight: bold; color: #BF360C; font-size: 1.1em; }
</style>
"""


# ─────────────────────────────────────────────
# DATOS
# ─────────────────────────────────────────────
def ohlcv_to_df(raw):
    df = pd.DataFrame(raw, columns=["time", "open", "high", "low", "close", "vol"])
    df["time"] = pd.to_datetime(df["time"], unit="ms")  # UTC sin zona
    df = df.set_index("time")
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.astype(float).dropna(subset=["close"])


def synth(sym, tf):
    """Datos sinteticos para probar la app sin conexion. NO son precios reales."""
    rng = np.random.default_rng(zlib.crc32((sym + tf).encode()) & 0xFFFFFFFF)
    n = LIMIT
    vol_r = {"1D": 0.045, "12H": 0.032, "4H": 0.02, "1H": 0.011}[tf]
    r = rng.normal(0.0003, vol_r, n)
    close = float(rng.uniform(0.01, 300)) * np.exp(np.cumsum(r))
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol_r / 3, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol_r / 3, n)))
    vol = rng.lognormal(10, 0.6, n) * (1 + 3 * (np.abs(r) > 1.5 * vol_r))  # mas volumen en velas grandes
    hrs = TF_MAP[tf]["hours"]
    end = pd.Timestamp.utcnow().tz_localize(None).floor(f"{hrs}h")
    idx = pd.date_range(end=end, periods=n, freq=f"{hrs}h")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "vol": vol}, index=idx)


DEMO_SYMS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "ADA/USDT", "DOGE/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT",
             "PEPE/USDT", "KCS/USDT"] + [f"ALT{i}/USDT" for i in range(1, 41)]


@st.cache_resource
def get_exchange():
    if ccxt is None:
        raise RuntimeError("ccxt no esta instalado")
    return ccxt.kucoin({"enableRateLimit": True})


def fetch_symbols():
    ex = get_exchange()
    markets = ex.load_markets()
    symbols = [s for s in markets if "/USDT" in s and markets[s]["active"]]
    symbols = [s for s in symbols if not any(x in s for x in ["3L", "3S", "USDC", "DAI", "PAX", "TUSD"])]
    return sorted(s for s in symbols if ":" not in s)  # sin perpetuos/futuros


def fetch_ohlcv(sym, tf, demo=False):
    if demo:
        return synth(sym, tf)
    raw = get_exchange().fetch_ohlcv(sym, timeframe=TF_MAP[tf]["code"], limit=LIMIT)
    df = ohlcv_to_df(raw)
    if df.empty:
        raise RuntimeError("KuCoin no devolvio velas")
    return df


# ─────────────────────────────────────────────
# MOTOR (valores fijos = los de tu Pine)
# ─────────────────────────────────────────────
RSI_LEN, SMOOTH, VOL_LEN, VOL_TH = 14, 5, 20, 1.5   # RSI PRO
M_FAST, M_SLOW, M_SIG = 12, 26, 9                    # MACD PRO (DEMA)
WINDOW = 3                                           # ALPHA IN "reciente" = ultimas 3 velas cerradas


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def dema(s, n):
    e1 = ema(s, n)
    return 2 * e1 - ema(e1, n)


def rsi_wilder(close, n=14):
    d = close.diff()
    ag = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    al = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rsi = 100 - 100 / (1 + ag / al.replace(0, np.nan))
    return rsi.where(al != 0, 100.0)


def last_bar_is_open(df, tf, now=None):
    now = now if now is not None else pd.Timestamp.utcnow().tz_localize(None)
    return df.index[-1] + pd.Timedelta(hours=TF_MAP[tf]["hours"]) > now


def compute(df):
    """Misma logica del Pine: rsi_smooth cruza 50 al alza y vol_z > 1.5. Mas el estado del MACD PRO."""
    close = df["close"].astype(float)
    rsi_s = dema(rsi_wilder(close, RSI_LEN), SMOOTH)
    v = df["vol"].astype(float)
    vz = (v - v.rolling(VOL_LEN).mean()) / v.rolling(VOL_LEN).std(ddof=0).replace(0, np.nan)  # ta.stdev = desvio poblacional
    cross = (rsi_s > 50) & (rsi_s.shift(1) <= 50)
    alpha = cross & (vz > VOL_TH)
    macd = dema(close, M_FAST) - dema(close, M_SLOW)
    sig = ema(macd, M_SIG)
    up = macd.diff() > 0
    dn = macd.diff() < 0
    # racha de velas seguidas subiendo (+) o bajando (-)
    g_up = (~up).cumsum(); g_dn = (~dn).cumsum()
    streak = up.groupby(g_up).cumsum() - dn.groupby(g_dn).cumsum()
    return pd.DataFrame({"close": close, "rsi": rsi_s, "volz": vz, "alpha": alpha, "macd": macd,
                         "signal": sig, "hist": macd - sig, "streak": streak.astype(int)}, index=df.index)


def macd_text(r):
    k = r["streak"]
    zona = "bajo 0" if r["macd"] < 0 else "sobre 0"
    if k > 0:
        return f"MACD ↑ {k}v {zona}"
    if k < 0:
        return f"MACD ↓ {-k}v {zona}"
    return f"MACD = {zona}"


def scan_tf(df, tf):
    if df is None or len(df) < 120:
        return None
    d = df
    if last_bar_is_open(d, tf):      # ignora la vela en formacion
        d = d.iloc[:-1]
    if len(d) < 120:
        return None
    f = compute(d)
    n = len(f)
    pos = np.where(f["alpha"].to_numpy())[0]
    since = int(n - 1 - pos[-1]) if len(pos) else None
    recent = since is not None and since <= WINDOW - 1
    # estado del MACD en la vela de la ultima alerta (la que se muestra)
    ref = f.iloc[pos[-1]] if len(pos) else None
    now = f.iloc[-1]
    return {"since": since, "recent": recent, "close": float(now["close"]), "rsi": float(now["rsi"]),
            "volz_alert": float(ref["volz"]) if ref is not None else None,
            "macd_now": macd_text(now), "macd_up": int(now["streak"]) > 0}


def cell_text(r):
    if r is None:
        return "n/d"
    if not r["recent"]:
        return "—"
    w = "ALPHA IN ahora" if r["since"] == 0 else f"ALPHA IN hace {r['since']}v"
    return f"{w} · {r['macd_now']}"


def build_matrix(raw, tf_sel):
    syms = sorted({s for tf in tf_sel for s in raw.get(tf, {})})
    rows = []
    for s in syms:
        row = {"Activo": s.replace("/USDT", ""), "Sector": get_crypto_sector(s)}
        n_alpha = n_up = 0
        price = None
        for tf in tf_sel:
            item = raw.get(tf, {}).get(s)
            r = scan_tf(item["df"], tf) if item else None
            row[tf] = cell_text(r)
            if r:
                price = price if price is not None else r["close"]
                if r["recent"]:
                    n_alpha += 1
                    n_up += int(r["macd_up"])
        row["TF con ALPHA IN"] = n_alpha
        row["…con MACD subiendo"] = n_up
        row["Precio"] = price
        rows.append(row)
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────
# EVIDENCIA HISTORICA
# ─────────────────────────────────────────────
HORIZ = (5, 10, 20)


def history_stats(raw, tf):
    keys = ["alpha", "alpha_up", "alpha_dn", "all"]
    acc = {k: [[] for _ in HORIZ] for k in keys}
    for s, item in raw.get(tf, {}).items():
        d = item["df"]
        if len(d) and last_bar_is_open(d, tf):
            d = d.iloc[:-1]
        if len(d) < 150:
            continue
        f = compute(d)
        c = f["close"]
        a = f["alpha"].to_numpy()
        up = (f["streak"] > 0).to_numpy()
        masks = {"alpha": a, "alpha_up": a & up, "alpha_dn": a & ~up, "all": np.arange(len(f)) >= 60}
        for k, h in enumerate(HORIZ):
            fwd = (c.shift(-h) / c - 1).to_numpy()
            for key, m in masks.items():
                v = fwd[m]
                acc[key][k].append(v[~np.isnan(v)])
    names = {"alpha": "ALPHA IN (todas)", "alpha_up": "ALPHA IN con MACD subiendo",
             "alpha_dn": "ALPHA IN con MACD NO subiendo", "all": "TODAS las velas"}
    rows = []
    for key in keys:
        row = {"Situación": names[key]}
        for k, h in enumerate(HORIZ):
            v = np.concatenate(acc[key][k]) if acc[key][k] else np.array([])
            row[f"N {h}v"] = len(v)
            row[f"% sube {h}v"] = float((v > 0).mean() * 100) if len(v) else np.nan
        v20 = np.concatenate(acc[key][2]) if acc[key][2] else np.array([])
        row["Prom 20v %"] = float(v20.mean() * 100) if len(v20) else np.nan
        row["Med 20v %"] = float(np.median(v20) * 100) if len(v20) else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────
# ESTILOS
# ─────────────────────────────────────────────
def color_cells(val):
    s = str(val)
    if "ALPHA IN" in s and "MACD ↑" in s:
        return "background-color: #2E7D32; color: white; font-weight: bold;"
    if "ALPHA IN" in s:
        return "background-color: #FFE0B2; color: #7A3E00; font-weight: bold;"
    return ""


def style_map(styler, fn, subset=None):
    return styler.map(fn, subset=subset) if hasattr(styler, "map") else styler.applymap(fn, subset=subset)


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
def main():
    st.set_page_config(layout="wide", page_title="SLY | ALPHA IN + MACD")
    st.markdown(CSS, unsafe_allow_html=True)
    ss = st.session_state
    ss.setdefault("raw", {})
    ss.setdefault("errors", [])
    ss.setdefault("crypto_list", [])

    st.title("🛡️ SLY | ALPHA IN (RSI PRO) + MACD · 1D · 12H · 4H · 1H")

    with st.sidebar:
        st.header("⚙️ Radar Cripto")
        demo = st.checkbox("Modo demo (datos sintéticos)", value=False)
        tf_sel = st.multiselect("Temporalidades", TF_ORDER, default=TF_ORDER)

        if st.button("📡 Sincronizar Mercado KuCoin"):
            if demo:
                ss["crypto_list"] = DEMO_SYMS
            else:
                try:
                    ss["crypto_list"] = fetch_symbols()
                    if not ss["crypto_list"]:
                        ss["errors"] = [("—", "—", "KuCoin no devolvio mercados")]
                except Exception as e:
                    ss["crypto_list"] = []
                    ss["errors"] = [("—", "—", f"No se pudo sincronizar: {str(e)[:140]}")]
            st.rerun()

        go = False
        if ss["crypto_list"]:
            st.caption(f"{len(ss['crypto_list'])} pares spot /USDT")
            lote = st.number_input("Tamaño de lote:", 5, 100, 30)
            total = (len(ss["crypto_list"]) // int(lote)) + 1
            batch_idx = st.selectbox("Lote:", range(total), format_func=lambda x: f"Lote {x + 1}")
            go = st.button("🚀 ACTUALIZAR Y ACUMULAR", type="primary")
        clear = st.button("🗑️ Limpiar memoria")

    if clear:
        ss["raw"] = {}
        ss["errors"] = []
        st.rerun()

    if go and tf_sel:
        subset = ss["crypto_list"][int(batch_idx) * int(lote): (int(batch_idx) + 1) * int(lote)]
        ss["errors"] = []
        prog = st.progress(0)
        total_calls = max(1, len(subset) * len(tf_sel))
        done = 0
        for sym in subset:
            for tf in tf_sel:
                done += 1
                prog.progress(min(1.0, done / total_calls), text=f"Auditando: {sym} · {tf}")
                try:
                    df = fetch_ohlcv(sym, tf, demo=demo)
                    ss["raw"].setdefault(tf, {})[sym] = {
                        "df": df, "bajado": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
                        "fuente": "SINTÉTICO (demo)" if demo else "KuCoin vía ccxt · fetch_ohlcv · spot"}
                except Exception as e:
                    ss["errors"].append((sym, tf, str(e)[:140]))
        st.rerun()

    raw = ss["raw"]
    if ss["errors"]:
        with st.expander(f"⚠️ {len(ss['errors'])} descargas fallidas (ver detalle)"):
            st.dataframe(pd.DataFrame(ss["errors"], columns=["Activo", "Temporalidad", "Motivo"]), use_container_width=True)

    tab1, tab2, tab3 = st.tabs(["📋 ALPHA IN", "🔍 Auditoría y evidencia", "ℹ️ Cómo se calcula"])

    with tab1:
        if not any(raw.values()):
            st.info("👈 Sincronice mercado, elija un lote y presione ACTUALIZAR Y ACUMULAR.")
        else:
            tf_show = [t for t in TF_ORDER if t in tf_sel and t in raw]
            dm = build_matrix(raw, tf_show)
            only_up = st.checkbox("Mostrar solo ALPHA IN con MACD subiendo", value=False)
            dff = dm[dm["TF con ALPHA IN"] > 0]
            if only_up:
                dff = dff[dff["…con MACD subiendo"] > 0]
            dff = dff.sort_values(["…con MACD subiendo", "TF con ALPHA IN", "Activo"], ascending=[False, False, True])

            st.subheader("📊 RESUMEN POR SECTOR")
            if len(dff):
                summ = dff.groupby("Sector")["Activo"].apply(list).reset_index()
                cols = st.columns(3)
                for i, r in summ.iterrows():
                    with cols[i % 3]:
                        st.markdown(f"<div class='sector-box'><div class='sector-title'>{r['Sector']}: {len(r['Activo'])}</div>"
                                    f"<div style='font-size:0.85em;'>{', '.join(r['Activo'])}</div></div>", unsafe_allow_html=True)
            else:
                st.info("Ningún activo tiene ALPHA IN reciente (últimas 3 velas cerradas) en el lote cargado.")
            st.subheader(f"📋 Activos con ALPHA IN ({len(dff)} de {len(dm)} cargados)")
            cols_show = ["Activo", "Sector"] + tf_show + ["TF con ALPHA IN", "…con MACD subiendo", "Precio"]
            st.dataframe(style_map(dff[cols_show].style, color_cells, subset=tf_show), use_container_width=True, height=600)
            st.download_button("⬇️ Descargar CSV", dff[cols_show].to_csv(index=False).encode("utf-8"),
                               file_name="sly_alpha_in.csv", mime="text/csv")
            st.caption("Verde = ALPHA IN con el MACD subiendo · naranja = ALPHA IN pero el MACD no sube · «MACD ↑ 4v bajo 0» = la línea MACD lleva 4 velas "
                       "seguidas subiendo y sigue negativa · «hace 2v» = la alerta fue hace 2 velas cerradas.")

    with tab2:
        if not any(raw.values()):
            st.info("Cargue lotes para auditar.")
        else:
            syms = sorted({s for v in raw.values() for s in v})
            a1, a2 = st.columns(2)
            sym = a1.selectbox("Activo", syms)
            tfs_av = [t for t in TF_ORDER if t in raw and sym in raw[t]]
            tf = a2.selectbox("Temporalidad", tfs_av)
            item = raw[tf][sym]
            d = item["df"]
            st.markdown(f"**Fuente:** {item['fuente']}  \n**Descargado:** {item['bajado']}  \n"
                        f"**Velas:** {len(d)} · **Desde:** {d.index[0]} · **Hasta:** {d.index[-1]} (UTC)")
            if last_bar_is_open(d, tf):
                st.caption("La última vela está en formación y se ignora.")
                d = d.iloc[:-1]
            if len(d) < 120:
                st.warning("Pocas velas para calcular de forma confiable.")
            else:
                f = compute(d)
                ev = f[f["alpha"]].copy()
                c = f["close"]
                for h in HORIZ:
                    ev[f"Ret {h}v %"] = ((c.shift(-h) / c - 1) * 100)[ev.index]
                st.markdown("**ALPHA IN anteriores** (más recientes primero)")
                evs = ev[["close", "rsi", "volz", "macd", "streak"] + [f"Ret {h}v %" for h in HORIZ]].iloc[::-1].head(30)
                st.dataframe(evs.rename(columns={"close": "Cierre", "rsi": "RSI suav.", "volz": "Vol Z", "macd": "MACD",
                                                 "streak": "Racha MACD"}).round(3), use_container_width=True)
                st.markdown("**Últimas 15 velas con el cálculo**")
                st.dataframe(f.tail(15).round(4), use_container_width=True)
            st.divider()
            tf_h = st.selectbox("Evidencia histórica en", [t for t in TF_ORDER if t in raw], key="tf_hist")
            st.markdown(f"**¿Qué pasó después de un ALPHA IN?** (todos los activos cargados en {tf_h}: {len(raw[tf_h])})")
            hs = history_stats(raw, tf_h)

            def _paint(df):
                out = pd.DataFrame("", index=df.index, columns=df.columns)
                base = df.iloc[3]
                for i in (0, 1, 2):
                    for h in HORIZ:
                        col = f"% sube {h}v"
                        v, ref = df.at[i, col], base[col]
                        if pd.notna(v) and pd.notna(ref) and df.at[i, f"N {h}v"] >= 30:
                            out.at[i, col] = ("background-color: #C8E6C9;" if v >= ref + 5 else
                                              "background-color: #FFCDD2;" if v <= ref - 5 else "")
                return out

            fmt = {c: "{:.1f}" for c in hs.columns if c.startswith(("%", "Prom", "Med"))}
            st.dataframe(hs.style.apply(_paint, axis=None).format(fmt), use_container_width=True)
            st.caption("Verde/rojo = 5 puntos o más mejor/peor que «TODAS las velas» (solo si N ≥ 30). KuCoin entrega máx. 1000 velas "
                       "(1H ≈ 41 días), por eso N suele ser chico. Tasa de acierto no es rentabilidad. El pasado no garantiza el futuro.")

    with tab3:
        st.markdown("""
### Qué calcula (igual que tu Pine «SLY - RSI PRO: Institutional Momentum»)
1. `RSI(14)` de los cierres → suavizado con `DEMA(5)` (`2·EMA − EMA(EMA)`).
2. `Z-score de volumen = (volumen − media de 20 velas) / desvío de 20 velas`.
3. **ALPHA IN** = el RSI suavizado pasa de ≤ 50 a > 50 **y** el Z-score de esa vela es mayor a 1.5.

### Qué agrega
- Cuando hay ALPHA IN (en las últimas 3 velas cerradas), cada celda dice si el **MACD PRO** (DEMA 12/26, señal 9) viene subiendo:
  **«MACD ↑ 4v bajo 0»** = la línea MACD lleva 4 velas seguidas subiendo y sigue negativa; **«sobre 0»** = es positiva; **↓** = viene bajando.

### De dónde sale la información
- Pares spot `/USDT` activos de KuCoin (sin 3L/3S, stablecoins ni perpetuos), por lotes, igual que tus monitores.
- Velas nativas `1d`, `12h`, `4h`, `1h` con `ccxt.kucoin().fetch_ohlcv(limit=1000)`. Volumen = el del par en KuCoin.
- La vela en formación se ignora, porque una alerta a mitad de vela puede desaparecer al cierre.

**Diferencias con TradingView:** TradingView usa el volumen del exchange que tengas en el gráfico y su historial completo; aquí son 1000 velas de KuCoin, así que el Z-score y el RSI pueden diferir levemente, sobre todo en las primeras velas. Verificá con tu gráfico en KuCoin.
Información educativa, no es recomendación de inversión.
""")


main()
