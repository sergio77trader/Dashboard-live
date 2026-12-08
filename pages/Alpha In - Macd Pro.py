# -*- coding: utf-8 -*-
"""
SLY | MACD ALPHA IN + FUERZA  (Streamlit · Cripto KuCoin)

Traduce el "ALPHA IN" de tu SLY RSI PRO al MACD PRO y lo combina con "MACD ganando fuerza":
  ALPHA IN  = el oscilador cruza su nivel de control al alza CON volumen institucional (Z-score > umbral)
              RSI PRO:  RSI suavizado cruza 50   |   MACD PRO: linea MACD (DEMA 12/26) cruza 0
  FUERZA    = el histograma (MACD - señal) sube N velas seguidas (y la linea MACD tambien),
              marcada como "bajo 0" (MACD < 0, recuperandose) o "sobre 0" (MACD > 0, acelerando)
Temporalidades: 1D · 12H · 4H · 1H (velas nativas de KuCoin, sin resampleo).
Base de datos y estructura: tus monitores cripto (ccxt + KuCoin, spot /USDT, lotes, session_state).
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
# MOTOR (MACD PRO + volumen Z, como tu Pine RSI PRO)
# ─────────────────────────────────────────────
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def dema(s, n):
    e1 = ema(s, n)
    return 2 * e1 - ema(e1, n)


def atr_wilder(df, n=14):
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def last_bar_is_open(df, tf, now=None):
    now = now if now is not None else pd.Timestamp.utcnow().tz_localize(None)
    return df.index[-1] + pd.Timedelta(hours=TF_MAP[tf]["hours"]) > now


def regime_array(close, ef, es):
    c = pd.Series(np.asarray(close, dtype=float))
    a, b = ema(c, ef).to_numpy(), ema(c, es).to_numpy()
    reg = np.where(a > b, 1, np.where(a < b, -1, 0))
    reg[: es - 1] = 0  # sin historial suficiente: sin dato
    return reg


def compute(df, p):
    """Todas las series y señales, vela por vela (sin mirar al futuro)."""
    close = df["close"].astype(float)
    ma = dema if p["use_dema"] else ema
    macd = ma(close, p["fast"]) - ma(close, p["slow"])
    sig = ema(macd, p["sig"])
    hist = macd - sig
    # Z-score de volumen: igual que ta.sma / ta.stdev (desvio poblacional) de Pine
    v = df["vol"].astype(float)
    vm = v.rolling(p["vol_len"]).mean()
    vs = v.rolling(p["vol_len"]).std(ddof=0)
    volz = (v - vm) / vs.replace(0, np.nan)
    vol_ok = volz > p["vol_th"]

    if p["alpha_mode"] == "cero":
        cross = (macd > 0) & (macd.shift(1) <= 0)
    else:
        cross = (macd > sig) & (macd.shift(1) <= sig.shift(1))
    alpha = cross & vol_ok

    # FUERZA: histograma y linea MACD suben N velas seguidas, con avance minimo medido en ATR
    n = p["n_up"]
    h_up = (hist.diff() > 0).astype(int).rolling(n).sum() == n
    m_up = (macd.diff() > 0).astype(int).rolling(n).sum() == n
    atr = atr_wilder(df)
    adv = (hist - hist.shift(n)) >= p["min_adv"] * atr
    strength = h_up & m_up & adv
    if p["need_above_sig"]:
        strength = strength & (hist > 0)
    # racha: cuantas velas seguidas lleva la fuerza activa
    grp = (~strength).cumsum()
    streak = strength.groupby(grp).cumsum().where(strength, 0)
    zone = np.where(macd < 0, "bajo", "sobre")
    out = pd.DataFrame({"close": close, "macd": macd, "signal": sig, "hist": hist, "volz": volz,
                        "cross": cross, "alpha": alpha, "strength": strength, "streak": streak.astype(int),
                        "zone": zone}, index=df.index)
    out["reg"] = regime_array(close.to_numpy(), p["ema_fast"], p["ema_slow"])
    return out


def scan_tf(df, tf, p):
    if df is None or len(df) < 120:
        return None
    d = df
    dropped = False
    if p["closed_only"] and last_bar_is_open(d, tf):
        d = d.iloc[:-1]
        dropped = True
    if len(d) < 120:
        return None
    f = compute(d, p)
    n = len(f)
    al_pos = np.where(f["alpha"].to_numpy())[0]
    since = int(n - 1 - al_pos[-1]) if len(al_pos) else None
    last = f.iloc[-1]
    return {"n": n, "alpha_since": since, "alpha_recent": since is not None and since <= p["window"] - 1,
            "alpha_volz": float(f["volz"].iloc[al_pos[-1]]) if len(al_pos) else None,
            "strength": bool(last["strength"]), "streak": int(last["streak"]), "zone": last["zone"],
            "macd": float(last["macd"]), "volz_now": None if pd.isna(last["volz"]) else float(last["volz"]),
            "regime": int(last["reg"]), "close": float(last["close"]), "dropped_open": dropped}


def cell_text(r):
    if r is None:
        return "n/d"
    parts = []
    if r["alpha_recent"]:
        s = r["alpha_since"]
        parts.append("ALPHA IN ahora" if s == 0 else f"ALPHA IN hace {s}v")
    if r["strength"]:
        parts.append(f"FUERZA↑ {r['zone']} 0 ({r['streak']}v)")
    return " · ".join(parts) if parts else "—"


def regime_text(r):
    if r is None:
        return "n/d"
    return {1: "▲ Alcista", -1: "▼ Bajista", 0: "sin dato EMA"}[r["regime"]]


def active(r, cond):
    if r is None:
        return False
    return {"ALPHA IN reciente": r["alpha_recent"],
            "FUERZA (cualquiera)": r["strength"],
            "FUERZA sobre 0": r["strength"] and r["zone"] == "sobre",
            "FUERZA bajo 0": r["strength"] and r["zone"] == "bajo",
            "ALPHA IN o FUERZA": r["alpha_recent"] or r["strength"]}[cond]


def build_matrix(raw, tf_sel, p):
    syms = sorted({s for tf in tf_sel for s in raw.get(tf, {})})
    rows = []
    for s in syms:
        row = {"Activo": s.replace("/USDT", ""), "_sym": s, "Sector": get_crypto_sector(s)}
        res = {}
        score = 0
        for tf in tf_sel:
            item = raw.get(tf, {}).get(s)
            r = scan_tf(item["df"], tf, p) if item else None
            res[tf] = r
            row[tf] = cell_text(r)
            row["EMA " + tf] = regime_text(r)
            if r is not None:
                score += int(r["alpha_recent"]) * 2 + int(r["strength"])
        row["Puntaje"] = score
        row["_res"] = res
        price = None
        for tf in ("1D", "4H", "12H", "1H"):
            r = res.get(tf)
            if r:
                price = r["close"]
                break
        row["Precio"] = price
        rows.append(row)
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────
# EVIDENCIA HISTORICA
# ─────────────────────────────────────────────
HORIZ = (5, 10, 20)


def history_stats(raw, tf, p):
    """Que paso despues de ALPHA IN y despues del INICIO de la fuerza, comparado con TODAS las velas."""
    keys = ["alpha", "f_sobre", "f_bajo", "all"]
    acc = {k: [[] for _ in HORIZ] for k in keys}
    for s, item in raw.get(tf, {}).items():
        d = item["df"]
        if p["closed_only"] and len(d) and last_bar_is_open(d, tf):
            d = d.iloc[:-1]
        if len(d) < 150:
            continue
        f = compute(d, p)
        c = f["close"]
        onset = f["strength"] & ~f["strength"].shift(1, fill_value=False)  # 1 evento por racha: sin solapar
        masks = {"alpha": f["alpha"].to_numpy(),
                 "f_sobre": (onset & (f["zone"] == "sobre")).to_numpy(),
                 "f_bajo": (onset & (f["zone"] == "bajo")).to_numpy(),
                 "all": (np.arange(len(f)) >= 60)}
        for k, h in enumerate(HORIZ):
            fwd = (c.shift(-h) / c - 1).to_numpy()
            for key, m in masks.items():
                v = fwd[m]
                acc[key][k].append(v[~np.isnan(v)])
    names = {"alpha": "ALPHA IN", "f_sobre": "Inicio FUERZA↑ sobre 0",
             "f_bajo": "Inicio FUERZA↑ bajo 0", "all": "TODAS las velas"}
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
    if s == "▲ Alcista":
        return "background-color: #E8F5E9; color: #2E7D32;"
    if s == "▼ Bajista":
        return "background-color: #FFEBEE; color: #C62828;"
    if "ALPHA IN" in s:
        return "background-color: #2E7D32; color: white; font-weight: bold;"
    if "FUERZA↑ sobre" in s:
        return "background-color: #C8E6C9; color: #1B5E20; font-weight: bold;"
    if "FUERZA↑ bajo" in s:
        return "background-color: #FFF9C4; color: #7A5C00; font-weight: bold;"
    return ""


def style_map(styler, fn, subset=None):
    return styler.map(fn, subset=subset) if hasattr(styler, "map") else styler.applymap(fn, subset=subset)


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
def main():
    st.set_page_config(layout="wide", page_title="SLY | MACD ALPHA IN + FUERZA")
    st.markdown(CSS, unsafe_allow_html=True)
    ss = st.session_state
    ss.setdefault("raw", {})
    ss.setdefault("errors", [])
    ss.setdefault("crypto_list", [])

    st.title("🛡️ SLY | MACD ALPHA IN + FUERZA (1D · 12H · 4H · 1H)")

    with st.sidebar:
        st.header("⚙️ Radar Cripto")
        demo = st.checkbox("Modo demo (datos sintéticos, sin conexión)", value=False)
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

        st.subheader("MACD PRO")
        use_dema = st.checkbox("DEMA (zero-lag) como tu Pine", value=True)
        fast = st.number_input("Rápida", 2, 100, 12)
        slow = st.number_input("Lenta", 3, 200, 26)
        sig = st.number_input("Señal", 2, 50, 9)

        st.subheader("ALPHA IN")
        alpha_mode = st.selectbox("Cruce del MACD", ["Cruza 0 al alza (como RSI cruza 50)", "Cruza su señal al alza"])
        vol_th = st.number_input("Umbral Z-score de volumen", 0.0, 6.0, 1.5, 0.1)
        vol_len = st.number_input("Ventana del Z-score (velas)", 5, 200, 20)

        st.subheader("FUERZA (MACD ganando fuerza)")
        n_up = st.number_input("Velas seguidas subiendo", 2, 10, 3)
        min_adv = st.number_input("Avance mínimo del histograma (en ATR)", 0.0, 2.0, 0.15, 0.05)
        need_above_sig = st.checkbox("Exigir MACD sobre su señal (histograma > 0)", value=False)

        st.subheader("Régimen EMA (descripción)")
        ema_fast = st.number_input("EMA rápida", 2, 500, 52)
        ema_slow = st.number_input("EMA lenta", 3, 1000, 260)

        st.subheader("Lectura")
        window = st.slider("ALPHA IN 'reciente' = últimas N velas", 1, 10, 3)
        closed_only = st.checkbox("Solo velas cerradas (ignora la vela en curso)", value=True)
        clear = st.button("🗑️ Limpiar memoria")

    p = {"fast": int(fast), "slow": int(slow), "sig": int(sig), "use_dema": bool(use_dema),
         "alpha_mode": "cero" if alpha_mode.startswith("Cruza 0") else "senal",
         "vol_th": float(vol_th), "vol_len": int(vol_len), "n_up": int(n_up), "min_adv": float(min_adv),
         "need_above_sig": bool(need_above_sig), "ema_fast": int(ema_fast),
         "ema_slow": max(int(ema_slow), int(ema_fast) + 1), "window": int(window), "closed_only": bool(closed_only)}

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
            st.dataframe(pd.DataFrame(ss["errors"], columns=["Activo", "Temporalidad", "Motivo"]),
                         use_container_width=True)

    tab1, tab2, tab3 = st.tabs(["📋 Señales", "🔍 Auditoría y evidencia", "ℹ️ Cómo se calcula y de dónde sale"])

    # ───────── TAB 1 ─────────
    with tab1:
        if not any(raw.values()):
            st.info("👈 Sincronice mercado, elija un lote y presione ACTUALIZAR Y ACUMULAR.")
        else:
            tf_show = [t for t in TF_ORDER if t in tf_sel and t in raw]
            dm = build_matrix(raw, tf_show, p)
            c1, c2, c3 = st.columns(3)
            req = c1.multiselect("Exigir la condición en:", tf_show, default=[])
            cond = c2.selectbox("Condición", ["ALPHA IN o FUERZA", "ALPHA IN reciente", "FUERZA (cualquiera)",
                                              "FUERZA sobre 0", "FUERZA bajo 0"])
            reg_f = c3.selectbox("Régimen EMA exigido (en las TF elegidas)", ["Cualquiera", "Alcista", "Bajista"])
            mask = pd.Series(True, index=dm.index)
            for t in req:
                mask &= dm["_res"].apply(lambda d, t=t: active(d.get(t), cond))
                if reg_f != "Cualquiera":
                    want = 1 if reg_f == "Alcista" else -1
                    mask &= dm["_res"].apply(lambda d, t=t: bool(d.get(t)) and d[t]["regime"] == want)
            if not req:
                mask &= dm["Puntaje"] > 0
            dff = dm[mask].sort_values(["Puntaje", "Activo"], ascending=[False, True])

            st.subheader("📊 RESUMEN POR SECTOR")
            if len(dff):
                summ = dff.groupby("Sector")["Activo"].apply(list).reset_index()
                cols = st.columns(3)
                for i, r in summ.iterrows():
                    with cols[i % 3]:
                        st.markdown(f"<div class='sector-box'><div class='sector-title'>{r['Sector']}: {len(r['Activo'])}</div>"
                                    f"<div style='font-size:0.85em;'>{', '.join(r['Activo'])}</div></div>",
                                    unsafe_allow_html=True)
            else:
                st.info("Ningún activo cumple los filtros actuales.")

            show_ema = st.checkbox("Mostrar columnas de régimen EMA", value=True)
            cols_show = ["Activo", "Sector"] + tf_show + (["EMA " + t for t in tf_show] if show_ema else []) + ["Puntaje", "Precio"]
            st.subheader(f"📋 Matriz ({len(dff)} de {len(dm)} activos cargados)")
            st.dataframe(style_map(dff[cols_show].style, color_cells, subset=tf_show + (["EMA " + t for t in tf_show] if show_ema else [])),
                         use_container_width=True, height=600)
            st.download_button("⬇️ Descargar CSV", dff[cols_show].to_csv(index=False).encode("utf-8"),
                               file_name="sly_macd_alpha.csv", mime="text/csv")
            st.caption("ALPHA IN = MACD cruza al alza con volumen Z-score sobre el umbral · FUERZA↑ = histograma y MACD subiendo N velas seguidas "
                       "(entre paréntesis, cuántas llevan) · «bajo 0» = MACD negativo recuperándose, «sobre 0» = MACD positivo acelerando · "
                       "Puntaje = 2 por cada ALPHA IN reciente + 1 por cada FUERZA activa.")

    # ───────── TAB 2 ─────────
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
            if p["closed_only"] and last_bar_is_open(d, tf):
                st.caption("La última vela está en formación y se ignora (opción «Solo velas cerradas»).")
                d = d.iloc[:-1]
            if len(d) < 120:
                st.warning("Pocas velas para calcular de forma confiable.")
            else:
                f = compute(d, p)
                ev = f[f["alpha"]].copy()
                c = f["close"]
                for h in HORIZ:
                    ev[f"Ret {h}v %"] = ((c.shift(-h) / c - 1) * 100)[ev.index]
                st.markdown("**ALPHA IN anteriores** (más recientes primero)")
                evs = ev[["close", "macd", "volz"] + [f"Ret {h}v %" for h in HORIZ]].iloc[::-1].head(30)
                st.dataframe(evs.rename(columns={"close": "Cierre", "macd": "MACD", "volz": "Vol Z"}).round(3),
                             use_container_width=True)
                st.markdown("**Últimas 15 velas con el cálculo**")
                st.dataframe(f.tail(15)[["close", "macd", "signal", "hist", "volz", "cross", "alpha", "strength", "streak", "zone"]].round(4),
                             use_container_width=True)

            st.divider()
            tf_h = st.selectbox("Evidencia histórica en", [t for t in TF_ORDER if t in raw], key="tf_hist")
            st.markdown(f"**¿Qué pasó después de las señales?** (todos los activos cargados en {tf_h}: {len(raw[tf_h])})")
            hs = history_stats(raw, tf_h, p)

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
            st.caption("Verde/rojo = 5 puntos o más mejor/peor que «TODAS las velas» (solo si N ≥ 30). La fuerza cuenta 1 evento por racha. "
                       "KuCoin entrega máx. 1000 velas: en 1H son ~41 días y en 4H ~166 días, por eso N puede ser chico. "
                       "En cripto la tendencia de fondo infla los % de suba. Tasa de acierto no es rentabilidad. El pasado no garantiza el futuro.")

    # ───────── TAB 3 ─────────
    with tab3:
        st.markdown("""
### Cómo se calcula

**ALPHA IN en tu RSI PRO (el original):** `RSI suavizado (DEMA 5)` cruza **50** al alza **y** el volumen de esa misma vela
tiene un *Z-score* mayor a 1.5, donde `Z = (volumen − media de 20 velas) / desvío de 20 velas`.
Es decir: el RSI pasa de bajo a sobre su nivel de control, y esa vela tuvo volumen inusualmente alto respecto de las últimas 20.

**ALPHA IN en esta app (MACD PRO):** el mismo esquema, cambiando el oscilador.
1. `MACD = DEMA(cierre, 12) − DEMA(cierre, 26)` · `Señal = EMA(MACD, 9)` · `Histograma = MACD − Señal`
2. Cruce: la línea MACD pasa de ≤ 0 a > 0 (el equivalente del 50 del RSI). Opcionalmente, que cruce su señal.
3. Volumen: Z-score de 20 velas > 1.5 (editable). Sin volumen alto, el cruce no cuenta.

**FUERZA (MACD ganando fuerza):** el histograma sube N velas seguidas **y** la línea MACD también,
con un avance mínimo medido en ATR para descartar movimientos mínimos.
- **bajo 0:** el MACD sigue negativo pero cada vez menos (recuperándose).
- **sobre 0:** el MACD es positivo y acelera.
Entre paréntesis ves cuántas velas lleva la racha.

**Régimen EMA (descripción):** EMA 52 vs EMA 260 de cada temporalidad. ▲ si la rápida está sobre la lenta. «sin dato EMA» si hay menos velas que la lenta.

### De dónde sale la información
- **Universo:** todos los pares spot `/USDT` activos de KuCoin (botón *Sincronizar*), sin apalancados (3L/3S), stablecoins ni perpetuos. Igual que tus otros monitores.
- **Velas:** `ccxt.kucoin().fetch_ohlcv(par, timeframe, limit=1000)`, en 1d, 12h, 4h y 1h nativos. Cada descarga guarda hora y fuente (pestaña Auditoría).
- **Volumen:** el volumen del par en KuCoin (en moneda base), no el volumen agregado de todo el mercado.
- **Vela en formación:** por defecto se ignora, porque una señal a mitad de vela puede desaparecer al cierre.
- **Límites:** KuCoin entrega 1000 velas por pedido. Los pares nuevos tienen poco historial. Un fallo de una temporalidad no afecta a las otras y se lista en «descargas fallidas».

Información educativa, no es recomendación de inversión.
""")


main()
