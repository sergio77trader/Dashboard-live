# -*- coding: utf-8 -*-
"""
SLY - Scanner: CRUCE ALCISTA EMA52 / EMA260 + ESTRATEGIA SS  (acciones, por lotes)

Filtra las acciones que hicieron RECIENTEMENTE el cruce alcista de la EMA 52 sobre la EMA 260
y que además cumplen tu estrategia "SLY - ESTRATEGIA - SS":
  Entrada : Heikin Ashi vira a verde + histograma MACD (DEMA 12/26/9) subiendo + RSI14 suavizado (DEMA 5) subiendo
  Salida  : vela HA roja + histograma bajando + RSI bajando
  (LONG only, sin pila de posiciones, la orden se ejecuta en la apertura de la vela siguiente)
Temporalidad: diario o semanal (la semana se arma desde datos diarios, cierre en viernes).
Datos: yfinance. Informativo, no es recomendación de inversión.
"""
import datetime as dt
import zlib
import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:  # sin yfinance -> solo modo demo
    yf = None

st.set_page_config(page_title="SLY · Cruce EMA52/260 + SS", layout="wide")

# ============================== UNIVERSO ==============================
SECTOR_MAP = {
    "ÍNDICES/ETFs": ["SPY", "QQQ", "DIA", "IWM", "VTI", "VOO", "VEA", "VWO", "EEM", "XLK", "XLF", "XLE", "XLV", "XLI", "XLP", "XLB", "XLU", "XLY", "XLC", "XLRE", "ARKK", "BITO", "IBIT"],
    "TECNOLOGÍA": ["AAPL", "MSFT", "NVDA", "GOOGL", "META", "AVGO", "AMD", "INTC", "QCOM", "TXN", "MU", "ADI", "AMAT", "LRCX", "KLAC", "ASML", "SNOW", "PLTR", "NOW", "CRM", "ADBE", "ORCL", "DELL", "SMCI"],
    "FINANCIERO": ["JPM", "BAC", "WFC", "GS", "MS", "C", "V", "MA", "AXP", "BLK", "SPGI", "CME", "ICE", "PYPL", "SQ", "HOOD"],
    "ENERGÍA/OIL": ["XOM", "CVX", "PBR", "SLB", "COP", "OXY", "HAL", "BKR", "VIST", "YPF", "TGS", "PAM"],
    "ARGENTINA (ADRs)": ["GGAL", "BMA", "BFR", "SUPV", "PAM", "PAMP", "EDN", "CEPU", "CRESY", "IRS", "LOMA", "MELI", "GLOB", "TX"],
    "CRIPTO/BLOCKCHAIN": ["BTC-USD", "ETH-USD", "MSTR", "COIN", "MARA", "RIOT", "BITX", "BITI", "IREN", "CLSK", "HUT"],
    "CONSUMO/RETAIL": ["AMZN", "TSLA", "WMT", "COST", "KO", "PEP", "MCD", "NKE", "SBUX", "TGT", "PG", "PM", "HD", "LOW", "EL", "MDLZ"],
    "SALUD/BIO": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "PFE", "AMGN", "TMO", "DHR", "BMY", "ISRG", "ABT"],
    "INDUSTRIAL/AÉREO": ["GE", "CAT", "BA", "HON", "RTX", "LMT", "DE", "UNP", "UPS", "FDX", "DAL", "AAL"]
}

RAW_TICKERS = "BIL, SPY, QQQ, ARKK, BOTZ, DBC, GLD, BND, VWO, VNQ, HYG, VEA, EMB, AAPL, AMZN, TSLA, MSFT, META, NVDA, GOOGL, ARGT, MELI, GLOB, TTWO, RKLB, HOOD, HOG, MSTR, COIN, SWK, INTC, AMD, DIS, GME, ABNB, AMC, KO, DIA, F, ADBE, MO, C, COST, DE, DOCU, GE, ETSY, HAL, CRM, HSBC, IBM, JD, JNJ, LMT, MA, MCD, NFLX, NKE, PYPL, PEP, PBR, SHOP, SNAP, SONY, SPOT, SBUX, TGT, UL, WMT, SMCI, JPM, WFC, AVGO, MU, LLY, UNH, V, QCOM, HD, BAC, GGAL, BABA, YPF, PAM, XOM, AMAT, GS, ACN, MARA, SNOW, ORCL, UBER, DELL, LRCX, CVX, CSCO, CRWD, CVNA, BA, VRT, HUBS, MRK, PLTR, NEE, CAT, PFE, LIN, CMG, GM, BKNG, PG, MRVL, LOW, TXN, ADI, MS, DAL, AMGN, T, LCID, ABBV, NOW, UPS, LEN, BMY, ENPH, SOUN, INTU, SPGI, CMCSA, DHR, AXP, DHI, RTX, BK, CME, PANW, KLAC, BLK, ICE, MDLZ, MRNA, VOO, VTI, VUG, VTV, IWF, IJH, IJR, VIG, VGT, XLK, VO, IWM, TLT, VB, SCHX, XLF, XLV, SCHF, MUB, XLE, XLI, XLY, VHT, SOXX, PHO, XLRE, SCHH, IYR, ICF, DUOL, LUV, AFRM, ITA, SH, IEF, VGIT, GOVT, SGOV, IBIT, EETH, SATL, RMAX, COMP, AGNT, OPAD, OPEN, SSO, SCHD, EWJ, EWZ, EWW, ECH, INDA, EWT, EWS, ENZL, EWA, DGRO, PINS, ZM, ULTA, PM, SCHW, MMM, FDX, CVS, PSX, DASH, KMB, MSI, MNST, TMO, EA, TMUS, ABT, BX, VZ, ISRG, DDOG, MCHI, BSV, IFS, BAP, BVN, TQQQ, SOXL, TMF, SPXL, UPRO, TECL, YINN, SQQQ, FAS, TNA, LABU, SPXS, SOXS, MCO, CL, MAR, KDP, UNP, TEAM, GEHC, SOFI, CCL, NET, WST, MKC, GDDY, HPE, MDB, WBD, KHC, EBAY, HLT, FISV, EEM, AAL, JMIA, BP, BB, BBD, SVXY, REK, VIST, ADM, TSM, RIOT, TLRY, NOC, CGC, GD, IIPR, SYM, NU, ANET, OXY, O, ASML, VEGI, OKLO, PFF, RDDT, SPYD, HSY, PTON, DJT, BITX, KODK, VIXY, RACE, LULU, HMC, FWONK, TS, TX, HIMS, ITUB, ABEV, BIDU, GRWG, HYFM, MANU, FAZ, FNGU, MSFU, AAPU, FBL, LOMA, DLTR, DUK, GPRK, NEM, SO, QBTS, RGTI, BITI, PCAR, NVO, UMAC, AXON, XYZ, PDD, NTES, SOS, RCAT, BN, VALE, ARM, QSI, TM, WM, URTH, BBAR, IRS, BIOX, EDN, SUPV, XP, BBAI, DAPP, TEM, KULR, INBS, TBX, EAT, LMND, UUUU, GDX, ASTS, RCL, APP, PAGS, TTT, UNCY, PL, NIO, CONY, CLOV, JOBY, UGL, TBF, BYND, TWLO, MMSI, LODE, TBT, CEG, UUP, OTLY, SHY, IEI, TLH, IREN, NWTG, FLIN, OSCR, ALAB, AMZY, APLY, AVY, BG, BIIB, BMA, CELH, CEPU, CRESY, DOW, DPZ, EWY, FXI, FXY, HON, HUT, IGPT, LAES, ONON, PYPY, SEDG, SLB, SNA, STLA, STZ, TTEK, URBN, VSCO, AAP, YBIT, ADP, HERO, ABSI, PDBA, MAGS, B, SMMT, SETH, SLV, PATH, AIQ, SHEL, TGS, PSQ, MKL, XLP, XPEV, DXYZ, MSTY, CRCL, PLBY, FIG, AOM, OWNB, BKR, SPYG, USO, APLD, ASPN, AUR, BITO, BKCH, BLDR, BLOK, CDNS, COO, DAVA, EIX, EL, ELF, EVTL, FEZ, FSLR, GAUZ, GPN, HDV, HELO, BMRN, VXUS, URA, ACWI, NVDL, GRAB, GTLB, VT, SPMO, QQQM, IONQ, TSLL, AMZU, SBET, JEPQ, JEPI, QYLD, TXRH, ABCL, AOK, VBR, IAU, IEO, ZETA, KBH, OMC, RYDE, SVCO, POOL, VYM, ANF, TMDX, MTUM, BMNR, TMQ, BNKK, VEEE, QNRX, HRZN"
TICKERS = sorted(set(t.strip() for t in RAW_TICKERS.split(",") if t.strip()))
SECTOR_OF = {}
for _s, _ms in SECTOR_MAP.items():
    for _t in _ms:
        SECTOR_OF.setdefault(_t, _s)

# ============================== PARAMETROS (fijos, igual que el Pine) ==============================
EMA_F, EMA_S = 52, 260
MF, MS_, MSIG = 12, 26, 9
RSI_LEN, RSI_SM = 14, 5
COMM = 0.001            # 0,1% por lado, solo para las estadísticas de operaciones
PERIOD = "10y"
CHUNK = 100             # tickers por pedido a yfinance dentro de un lote
TFS = ["Diario", "Semanal"]
DEFAULT_WINDOW = {"Diario": 60, "Semanal": 12}
MIN_BARS = {"Diario": 600, "Semanal": 120}      # menos que esto: no se analiza
WARM_BARS = {"Diario": 780, "Semanal": 400}     # menos que esto: la EMA260 aún no converge (marca *)


# ============================== MOTOR ==============================
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def dema(s, n):
    e1 = ema(s, n)
    return 2 * e1 - ema(e1, n)


def rsi_wilder(s, n=RSI_LEN):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(dn != 0, 100.0)


def ha_green(o, h, l, c):
    hc = ((o + h + l + c) / 4).to_numpy(float)
    ho = np.empty(len(hc))
    if len(hc) == 0:
        return pd.Series([], dtype=bool, index=o.index)
    ho[0] = (o.iloc[0] + c.iloc[0]) / 2
    for i in range(1, len(hc)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return pd.Series(hc > ho, index=o.index)


def to_weekly(d):
    return d.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()


def drop_open_week(w, last_daily, today):
    """Saca la última vela semanal si todavía no cerró (su viernes no llegó)."""
    if len(w) and not ((last_daily >= w.index[-1]) or (today > w.index[-1])):
        return w.iloc[:-1]
    return w


def indicators(x):
    o, h, l, c = x["Open"], x["High"], x["Low"], x["Close"]
    e52, e260 = ema(c, EMA_F), ema(c, EMA_S)
    macd = dema(c, MF) - dema(c, MS_)
    hist = macd - ema(macd, MSIG)
    rs = dema(rsi_wilder(c), RSI_SM)
    g = ha_green(o, h, l, c)
    out = pd.DataFrame({"e52": e52, "e260": e260, "hist": hist, "rs": rs, "g": g}, index=x.index)
    out["bull"] = out["e52"] > out["e260"]
    out["hist_up"] = out["hist"] > out["hist"].shift(1)
    out["rs_up"] = out["rs"] > out["rs"].shift(1)
    # --- Pine original: is_authorized = bull or (enable_bearish_longs(=true) and bear) -> siempre autorizado ---
    flip = out["g"] & ~out["g"].shift(1, fill_value=True)
    out["entry_sig"] = (flip & out["hist_up"] & out["rs_up"]).fillna(False)
    out["exit_sig"] = ((~out["g"]) & (out["hist"] < out["hist"].shift(1)) &
                       (out["rs"] < out["rs"].shift(1))).fillna(False)
    cross = out["bull"] & ~out["bull"].shift(1, fill_value=True)
    cross.iloc[:EMA_S] = False                      # sin cruces falsos del arranque de las EMAs
    out["cross_up"] = cross
    return out


def simulate(x, ind):
    """Estrategia SS: orden al cierre de la vela, ejecución en la apertura de la siguiente."""
    idx, o, c = x.index, x["Open"].to_numpy(float), x["Close"].to_numpy(float)
    ent, ext = ind["entry_sig"].to_numpy(), ind["exit_sig"].to_numpy()
    trades, pos, p_in, p_out, e_i = [], False, False, False, None
    for i in range(len(idx)):
        if p_in:
            pos, e_i, p_in = True, i, False
        if p_out:
            trades.append(_trade(idx, o, e_i, i, True))
            pos, p_out = False, False
        if not pos and not p_in and ent[i]:
            p_in = True
        elif pos and not p_out and ext[i]:
            p_out = True
    if pos:
        trades.append(_trade(idx, o, e_i, len(idx) - 1, False, c[-1]))
    state = "Señal de entrada HOY" if p_in else (("LONG · salida HOY" if p_out else "LONG abierto") if pos else "Fuera")
    return trades, state


def _trade(idx, o, i0, i1, closed, last_close=None):
    p0 = o[i0]
    p1 = o[i1] if closed else last_close
    ret = ((p1 * (1 - COMM)) / (p0 * (1 + COMM)) - 1) * 100
    return {"entrada": idx[i0], "salida": idx[i1] if closed else None, "px_ent": float(p0), "px_sal": float(p1),
            "ret": float(ret), "velas": int(i1 - i0), "cerrada": closed}


def analyze_tf(x, tf):
    if len(x) < MIN_BARS[tf]:
        return None
    ind = indicators(x)
    trades, state = simulate(x, ind)
    n = len(x)
    ci = np.flatnonzero(ind["cross_up"].to_numpy())
    last_cross = int(ci[-1]) if len(ci) else None
    c = x["Close"].to_numpy(float)
    cur = trades[-1] if trades and not trades[-1]["cerrada"] else None
    last_entry = trades[-1]["entrada"] if trades else None
    row = {
        "Precio": float(c[-1]),
        "Alcista hoy": bool(ind["bull"].iloc[-1]),
        "Cruce": x.index[last_cross] if last_cross is not None else None,
        "Velas desde cruce": (n - 1 - last_cross) if last_cross is not None else None,
        "Ret. desde cruce %": ((c[-1] / c[last_cross] - 1) * 100) if last_cross is not None else None,
        "EMA52 vs 260 %": float((ind["e52"].iloc[-1] / ind["e260"].iloc[-1] - 1) * 100),
        "Precio vs EMA52 %": float((c[-1] / ind["e52"].iloc[-1] - 1) * 100),
        "Estado SS": state,
        "Últ. entrada SS": last_entry,
        "Entrada vs cruce": None,
        "Ret. posición %": cur["ret"] if cur else None,
        "HA verde": bool(ind["g"].iloc[-1]),
        "MACD sube": bool(ind["hist_up"].iloc[-1]),
        "RSI sube": bool(ind["rs_up"].iloc[-1]),
        "RSI verde": bool(ind["rs"].iloc[-1] > 50),
        "Velas": n,
        "Fecha dato": x.index[-1],
    }
    if cur and last_cross is not None:
        row["Entrada vs cruce"] = int(x.index.get_loc(cur["entrada"]) - last_cross)   # >0: entró después del cruce
    return {"row": row, "trades": trades}


def analyze(d, today=None):
    d = d[["Open", "High", "Low", "Close"]].dropna().astype(float)
    today = pd.Timestamp(today or dt.date.today())
    out = {}
    r = analyze_tf(d, "Diario")
    if r is not None:
        out["Diario"] = r
    w = drop_open_week(to_weekly(d), d.index[-1], today)
    r = analyze_tf(w, "Semanal")
    if r is not None:
        out["Semanal"] = r
    return out or None


# ============================== DATOS ==============================
def demo_ohlc(seed, n=2600):
    rng = np.random.default_rng(seed)
    drift = np.where(np.arange(n) < n * 0.55, -0.0003, 0.0011)     # baja y luego sube: genera cruces alcistas
    r = rng.normal(drift, 0.017, n)
    c = 100 * np.exp(np.cumsum(r))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.003, n))
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, n)))
    ix = pd.bdate_range(end=pd.Timestamp(dt.date.today()), periods=n)
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c}, index=ix)


def download(tickers, demo=False, progress=None):
    out, fails = {}, []
    if demo:
        for t in tickers:
            out[t] = demo_ohlc(zlib.crc32(t.encode()))
        return out, fails
    if yf is None:
        return out, list(tickers)
    for k in range(0, len(tickers), CHUNK):
        part = list(tickers[k:k + CHUNK])
        try:
            raw = yf.download(part, period=PERIOD, interval="1d", auto_adjust=True,
                              group_by="ticker", threads=True, progress=False)
        except Exception:
            raw = None
        for t in part:
            try:
                if raw is None or raw.empty:
                    raise ValueError
                x = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
                x = x[["Open", "High", "Low", "Close"]].dropna()
                x.index = pd.DatetimeIndex(x.index).tz_localize(None)
                if len(x) < MIN_BARS["Diario"]:
                    raise ValueError
                out[t] = x
            except Exception:
                fails.append(t)
        if progress:
            progress(min(k + CHUNK, len(tickers)) / len(tickers))
    return out, fails


def run_batch(tickers, demo, progress=None):
    data, fails = download(tickers, demo, progress)
    rows = {tf: {} for tf in TFS}
    trs = {tf: {} for tf in TFS}
    for t, d in data.items():
        try:
            r = analyze(d)
        except Exception:
            r = None
        if r is None:
            fails.append(t)
            continue
        for tf, v in r.items():
            v["row"]["Sector"] = SECTOR_OF.get(t, "OTROS")
            rows[tf][t] = v["row"]
            trs[tf][t] = v["trades"]
    return rows, trs, fails


# ============================== TABLA / FILTROS ==============================
def fmt_date(x):
    return "" if x is None or pd.isna(x) else pd.Timestamp(x).strftime("%Y-%m-%d")


def yn(v, up="↑", down="↓"):
    return up if v else down


def build_table(rows, tf):
    recs = []
    for t, r in rows.items():
        recs.append({
            "Ticker": t + ("*" if r["Velas"] < WARM_BARS[tf] else ""),
            "Sector": r["Sector"],
            "Precio": r["Precio"],
            "Cruce EMA52>260": fmt_date(r["Cruce"]),
            "Velas desde cruce": r["Velas desde cruce"],
            "Ret. desde cruce %": r["Ret. desde cruce %"],
            "EMA52 vs 260 %": r["EMA52 vs 260 %"],
            "Precio vs EMA52 %": r["Precio vs EMA52 %"],
            "Estado SS": r["Estado SS"],
            "Últ. entrada SS": fmt_date(r["Últ. entrada SS"]),
            "Entrada vs cruce (velas)": r["Entrada vs cruce"],
            "Ret. posición %": r["Ret. posición %"],
            "HA": "🟢" if r["HA verde"] else "🔴",
            "MACD": yn(r["MACD sube"]),
            "RSI": ("🟢" if r["RSI verde"] else "🔴") + yn(r["RSI sube"]),
            "_alc": r["Alcista hoy"], "_t": t,
        })
    return pd.DataFrame(recs)


def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


STATES = ["LONG abierto o señal hoy", "Solo LONG abierto", "Solo señal de entrada hoy", "Cualquiera (solo cruce)"]


def apply_filters(df, window, state, after_cross, sector):
    m = df["_alc"] & df["Velas desde cruce"].notna() & (df["Velas desde cruce"] <= window)
    es = df["Estado SS"]
    if state == STATES[0]:
        m &= es.str.startswith("LONG") | es.str.startswith("Señal")
    elif state == STATES[1]:
        m &= es.str.startswith("LONG")
    elif state == STATES[2]:
        m &= es.str.startswith("Señal")
    if after_cross:
        m &= df["Entrada vs cruce (velas)"].fillna(-1) >= 0
    if sector != "Todos":
        m &= df["Sector"] == sector
    return df[m].sort_values("Velas desde cruce")


# ============================== UI ==============================
def main():
    st.title("SLY · Cruce alcista EMA52/EMA260 + Estrategia SS")
    st.caption("Acciones que cruzaron EMA52 sobre EMA260 hace poco y que hoy cumplen tu estrategia SS · por lotes")

    ss = st.session_state
    ss.setdefault("rows", {tf: {} for tf in TFS})
    ss.setdefault("trades", {tf: {} for tf in TFS})
    ss.setdefault("fails", [])
    ss.setdefault("next", 0)

    with st.sidebar:
        st.header("Lote")
        size = st.number_input("Tamaño de lote (acciones)", 50, 500, 500, 50)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        st.header("Filtros")
        tf = st.radio("Temporalidad", TFS, horizontal=True)
        window = st.number_input("Cruce en las últimas N velas", 1, 400, DEFAULT_WINDOW[tf], 1,
                                 help="Diario: 60 velas ≈ 3 meses. Semanal: 12 velas ≈ 3 meses.")
        state = st.selectbox("Estrategia SS", STATES)
        after_cross = st.checkbox("Solo si la entrada SS fue DESPUÉS del cruce", value=False)
        sectors = ["Todos"] + sorted(set(SECTOR_OF.values()) | {"OTROS"})
        sector = st.selectbox("Sector", sectors)

    n = len(TICKERS)
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("▶ Escanear próximo lote"):
        lot = TICKERS[ss.next: ss.next + int(size)]
        if lot:
            bar = st.progress(0.0, text=f"Lote {ss.next + 1}–{ss.next + len(lot)} de {n}…")
            r, t, f = run_batch(lot, demo, lambda p: bar.progress(p))
            for k in TFS:
                ss.rows[k].update(r[k]); ss.trades[k].update(t[k])
            ss.fails += f
            ss.next += len(lot)
            bar.empty()
    if c2.button("⏩ Escanear todo lo que falta"):
        bar = st.progress(0.0, text="Escaneando…")
        while ss.next < n:
            lot = TICKERS[ss.next: ss.next + int(size)]
            r, t, f = run_batch(lot, demo)
            for k in TFS:
                ss.rows[k].update(r[k]); ss.trades[k].update(t[k])
            ss.fails += f
            ss.next += len(lot)
            bar.progress(min(ss.next / n, 1.0))
        bar.empty()
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        r, t, f = run_batch(lot, demo)
        for k in TFS:
            ss.rows[k].update(r[k]); ss.trades[k].update(t[k])
        ss.fails += f
    if c4.button("🗑 Reiniciar"):
        ss.rows = {k: {} for k in TFS}; ss.trades = {k: {} for k in TFS}; ss.fails = []; ss.next = 0
        st.rerun()

    ok = len(ss.rows["Diario"])
    st.progress(min(ss.next / n, 1.0), text=f"{min(ss.next, n)}/{n} procesados · {ok} OK · {len(set(ss.fails))} sin datos suficientes")
    rows = ss.rows[tf]
    if not rows:
        st.info("Tocá «Escanear próximo lote» para empezar.")
        return

    df = build_table(rows, tf)
    view = apply_filters(df, int(window), state, after_cross, sector)

    tab1, tab2, tab3, tab4 = st.tabs(["📋 Resultado", "📈 Operaciones SS", "🔎 Detalle", "ℹ️ Notas"])
    with tab1:
        nb = int(df["_alc"].sum())
        st.write(f"**{len(view)}** acciones cumplen · {nb} de {len(df)} están hoy con EMA52 > EMA260 ({tf.lower()})")
        show = view.drop(columns=["_alc", "_t"]).reset_index(drop=True)
        show_df(show, hide_index=True, height=620,
                column_config={"Precio": st.column_config.NumberColumn(format="%.2f"),
                               "Ret. desde cruce %": st.column_config.NumberColumn(format="%.1f"),
                               "EMA52 vs 260 %": st.column_config.NumberColumn(format="%.1f"),
                               "Precio vs EMA52 %": st.column_config.NumberColumn(format="%.1f"),
                               "Ret. posición %": st.column_config.NumberColumn(format="%.1f")})
        st.download_button("⬇ CSV", show.to_csv(index=False).encode("utf-8-sig"), "sly_cruce_ema_ss.csv", "text/csv")
        st.caption("* = pocas velas históricas: la EMA260 todavía no es confiable. "
                   "«Entrada vs cruce»: velas entre el cruce y la entrada de la posición abierta (negativo = ya estaba adentro antes del cruce).")

    with tab2:
        tk = set(view["_t"])
        allt = [dict(t, ticker=k) for k, v in ss.trades[tf].items() if k in tk for t in v]
        C = pd.DataFrame([t for t in allt if t["cerrada"]])
        if C.empty:
            st.info("Todavía no hay operaciones cerradas para las acciones filtradas.")
        else:
            a, b, c_, d_, e_ = st.columns(5)
            a.metric("Operaciones cerradas", len(C))
            b.metric("% ganadoras", f"{(C.ret > 0).mean() * 100:.0f}%")
            c_.metric("Retorno medio", f"{C.ret.mean():.1f}%")
            d_.metric("Mediana", f"{C.ret.median():.1f}%")
            gw, gl = C.ret[C.ret > 0].sum(), -C.ret[C.ret < 0].sum()
            e_.metric("Profit factor", f"{gw / gl:.2f}" if gl > 0 else "∞")
            st.warning("Ojo: universo de tickers de HOY (sesgo de supervivencia), operaciones solapadas entre acciones, "
                       "comisión 0,1% por lado, sin stop. Sirve para comparar, no como rendimiento esperado.")

    with tab3:
        opts = sorted(rows.keys())
        pick = st.selectbox("Ticker", opts)
        tr = pd.DataFrame(ss.trades[tf].get(pick, []))
        if tr.empty:
            st.write("Sin operaciones en el historial descargado.")
        else:
            tr["entrada"] = tr["entrada"].map(fmt_date); tr["salida"] = tr["salida"].map(fmt_date)
            show_df(tr.rename(columns={"px_ent": "Px ent.", "px_sal": "Px sal.", "ret": "Ret %", "cerrada": "Cerrada"}), hide_index=True)

    with tab4:
        st.markdown("""
- **Cruce alcista:** la EMA 52 pasa de estar por debajo (o igual) a estar por encima de la EMA 260. Solo se listan los que **siguen alcistas hoy** (no hubo cruce de vuelta).
- **Estrategia SS (tu Pine original):** entrada cuando la vela Heikin Ashi vira a verde + el histograma MACD (DEMA 12/26/9) sube + el RSI14 suavizado (DEMA 5) sube; salida con HA roja + histograma y RSI bajando. Long only. La orden se ejecuta en la apertura de la vela siguiente.
- **Estados:** *LONG abierto* (la estrategia estaría adentro), *Señal de entrada HOY* (se cumple en la última vela, entraría en la siguiente), *LONG · salida HOY* (la salida se activó hoy), *Fuera*.
- **Autorización:** con «Autorizar LONGs en tendencia bajista» activo (como en tu Pine) la estrategia opera siempre; el filtro de régimen lo da el cruce.
- **Semanal:** se arma desde datos diarios (viernes) y solo usa semanas cerradas. Diario: la última vela puede estar en formación si se corre con el mercado abierto.
- **Fuente:** yfinance. Si un lote falla, usá «Reintentar fallidos». Informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
