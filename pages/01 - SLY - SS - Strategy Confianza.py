# -*- coding: utf-8 -*-
"""
SLY - ¿Dónde opera mejor la estrategia SS?  Acierto por ZONA de EMA, en todo el universo de acciones (por lotes)

Para cada acción simula tu estrategia "SLY - ESTRATEGIA - SS" (long only):
  Entrada : Heikin Ashi vira a verde + histograma MACD (DEMA 12/26/9) subiendo + RSI14 suavizado (DEMA 5) subiendo
  Salida  : CRUCE BAJISTA DEL MACD (línea MACD DEMA 12/26 cruza hacia abajo su señal 9)  [nueva]
            (opcional para comparar: la salida original = vela HA roja + histograma bajando + RSI bajando)
  La orden se ejecuta en la apertura de la vela siguiente a la señal (como TradingView).
y clasifica cada operación según dónde cerró el precio en la vela de la SEÑAL:
  Z1 = debajo de la EMA 260 · Z2 = entre la EMA 260 y la EMA 52 (alcista igualmente) · Z3 = sobre la EMA 52 y la 260
Luego junta TODAS las operaciones y muestra % de acierto, retorno, profit factor, intervalo de confianza y estabilidad por zona.
Temporalidades: semanal (armada desde el diario, cierre en viernes) y diario. Datos: yfinance.
Informativo, no es recomendación de inversión. Backtest != resultado futuro.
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

st.set_page_config(page_title="SLY · Acierto por zona", layout="wide")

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
CHUNK = 100             # tickers por pedido a yfinance dentro de un lote
TFS = ["Semanal", "Diario"]
ZN = {1: "Z1 · bajo EMA260", 2: "Z2 · entre EMA260 y EMA52", 3: "Z3 · sobre EMA52"}
MIN_BARS = {"Diario": 600, "Semanal": 120}
MODES = {"MACD": "Cruce bajista del MACD (nueva)", "ORIG": "Original SS (HA roja + MACD y RSI bajando)"}
MIN_N = 30              # operaciones mínimas por zona para sacar conclusiones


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
    hist_up = hist > hist.shift(1)
    rs_up = rs > rs.shift(1)
    flip = g & ~g.shift(1, fill_value=True)
    # Pine: is_authorized = bull or (enable_bearish_longs(=true) and bear) -> siempre autorizado
    entry = (flip & hist_up & rs_up).fillna(False)
    exit_ = ((~g) & (hist < hist.shift(1)) & (rs < rs.shift(1))).fillna(False)
    xmacd = ((hist.shift(1) >= 0) & (hist < 0)).fillna(False)      # ta.crossunder(macd, señal)
    zone = np.where(c < e260, 1, np.where(c < e52, 2, 3))
    return pd.DataFrame({"entry": entry, "exit": exit_, "xmacd": xmacd, "zone": zone}, index=x.index)


def simulate(x, ind, exit_col="xmacd"):
    """Orden al cierre de la vela, ejecución en la apertura de la siguiente. Zona = la de la vela de la señal.
    exit_col: 'xmacd' = cruce bajista del MACD · 'exit' = salida original (HA roja + histograma y RSI bajando)."""
    idx, o, c = x.index, x["Open"].to_numpy(float), x["Close"].to_numpy(float)
    ent, ext, zon = ind["entry"].to_numpy(), ind[exit_col].to_numpy(), ind["zone"].to_numpy()
    trades, pos, p_in, p_out, e_i, sig_i = [], False, False, False, None, None
    for i in range(len(idx)):
        if p_in:
            pos, e_i, p_in = True, i, False
        if p_out:
            trades.append(_trade(idx, o, e_i, i, sig_i, zon, True))
            pos, p_out = False, False
        if not pos and not p_in and ent[i]:
            p_in, sig_i = True, i
        elif pos and not p_out and ext[i]:
            p_out = True
    if pos:
        trades.append(_trade(idx, o, e_i, len(idx) - 1, sig_i, zon, False, c[-1]))
    return trades


def _trade(idx, o, i0, i1, sig_i, zon, closed, last_close=None):
    warm = sig_i < EMA_S                              # EMA260 sin converger: no se cuenta
    return {"zona": 0 if warm else int(zon[sig_i]), "señal": idx[sig_i], "entrada": idx[i0],
            "salida": idx[i1] if closed else None, "px_ent": float(o[i0]),
            "px_sal": float(o[i1] if closed else last_close), "velas": int(i1 - i0), "cerrada": closed}


def analyze(d, today=None):
    d = d[["Open", "High", "Low", "Close"]].dropna().astype(float)
    today = pd.Timestamp(today or dt.date.today())
    out = {}
    if len(d) >= MIN_BARS["Diario"]:
        ind = indicators(d)
        out["Diario"] = {"MACD": simulate(d, ind, "xmacd"), "ORIG": simulate(d, ind, "exit")}
    w = drop_open_week(to_weekly(d), d.index[-1], today)
    if len(w) >= MIN_BARS["Semanal"]:
        ind = indicators(w)
        out["Semanal"] = {"MACD": simulate(w, ind, "xmacd"), "ORIG": simulate(w, ind, "exit")}
    return out or None


# ============================== ESTADISTICA ==============================
def wilson(w, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = w / n
    den = 1 + z * z / n
    ctr = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, ctr - half) * 100, min(1.0, ctr + half) * 100)


def returns(T, comm):
    c = comm / 100.0
    return ((T["px_sal"] * (1 - c)) / (T["px_ent"] * (1 + c)) - 1) * 100


def zone_table(T):
    """T: operaciones CERRADAS con zona>0 y columna ret. Devuelve tabla por zona + total."""
    if T.empty:
        return pd.DataFrame()
    mid = T["señal"].sort_values().iloc[len(T) // 2]            # mitad de la muestra por fecha de señal
    rows = []
    for key, X in [(1, T[T.zona == 1]), (2, T[T.zona == 2]), (3, T[T.zona == 3]), (0, T)]:
        n = len(X)
        w = int((X.ret > 0).sum())
        lo, hi = wilson(w, n)
        gw, gl = X.ret[X.ret > 0].sum(), -X.ret[X.ret < 0].sum()
        a, b = X[X["señal"] < mid], X[X["señal"] >= mid]
        rows.append({
            "Zona": "TOTAL" if key == 0 else ZN[key], "_k": key, "Operaciones": n, "Ganadoras": w,
            "% Acierto": w / n * 100 if n else np.nan,
            "IC 95% acierto": f"{lo:.0f}–{hi:.0f}%" if n else "—", "_lo": lo, "_hi": hi,
            "Ret. medio %": X.ret.mean() if n else np.nan, "Mediana %": X.ret.median() if n else np.nan,
            "Prof. factor": (gw / gl if gl > 0 else np.inf) if n else np.nan,
            "Velas medias": X.velas.mean() if n else np.nan,
            "Acierto 1ª mitad %": (a.ret > 0).mean() * 100 if len(a) else np.nan, "n 1ª": len(a),
            "Acierto 2ª mitad %": (b.ret > 0).mean() * 100 if len(b) else np.nan, "n 2ª": len(b),
        })
    return pd.DataFrame(rows)


def verdict(tab):
    """Texto de conclusión prudente a partir de los intervalos de confianza."""
    Z = tab[tab._k > 0]
    ok = Z[Z["Operaciones"] >= MIN_N]
    if len(ok) < 2:
        return "Todavía no hay suficientes operaciones por zona (mínimo %d) para comparar. Escaneá más lotes." % MIN_N
    best = ok.sort_values("% Acierto", ascending=False).iloc[0]
    msgs = [f"Mayor acierto: **{best['Zona']}** ({best['% Acierto']:.1f}%, {int(best['Operaciones'])} operaciones)."]
    for _, r in ok.iterrows():
        if r["_k"] == best["_k"]:
            continue
        if best["_lo"] > r["_hi"]:
            msgs.append(f"Frente a {r['Zona']} ({r['% Acierto']:.1f}%): la diferencia **probablemente es real** (los intervalos de confianza no se solapan).")
        else:
            msgs.append(f"Frente a {r['Zona']} ({r['% Acierto']:.1f}%): los intervalos se solapan → **no se puede distinguir de ruido**.")
    return "\n\n".join(msgs)


def compare_modes(C0):
    rows = []
    for key, name in [(1, ZN[1]), (2, ZN[2]), (3, ZN[3]), (0, "TOTAL")]:
        r = {"Zona": name}
        for m, lab in (("MACD", "MACD"), ("ORIG", "Orig.")):
            X = C0[(C0.modo == m) & ((C0.zona == key) if key else (C0.zona > 0))]
            nn = len(X)
            gw, gl = X.ret[X.ret > 0].sum(), -X.ret[X.ret < 0].sum()
            r[f"Ops {lab}"] = nn
            r[f"Acierto % {lab}"] = (X.ret > 0).mean() * 100 if nn else np.nan
            r[f"Ret. medio % {lab}"] = X.ret.mean() if nn else np.nan
            r[f"Prof. factor {lab}"] = (gw / gl if gl > 0 else np.inf) if nn else np.nan
            r[f"Peor op. % {lab}"] = X.ret.min() if nn else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


# ============================== DATOS ==============================
def demo_ohlc(seed, n=2600):
    rng = np.random.default_rng(seed)
    drift = 0.0006 * np.sin(np.arange(n) / 260.0)                   # ciclos de suba y baja
    r = rng.normal(drift, 0.017, n)
    c = 100 * np.exp(np.cumsum(r))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.003, n))
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, n)))
    ix = pd.bdate_range(end=pd.Timestamp(dt.date.today()), periods=n)
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c}, index=ix)


def download(tickers, period, demo=False, progress=None):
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
            raw = yf.download(part, period=period, interval="1d", auto_adjust=True,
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


def run_batch(tickers, period, demo, progress=None):
    data, fails = download(tickers, period, demo, progress)
    trades = {tf: [] for tf in TFS}
    done = {tf: set() for tf in TFS}
    for t, d in data.items():
        try:
            r = analyze(d)
        except Exception:
            r = None
        if r is None:
            fails.append(t)
            continue
        for tf, modes in r.items():
            done[tf].add(t)
            for mode, trs in modes.items():
                for tr in trs:
                    trades[tf].append(dict(tr, ticker=t, sector=SECTOR_OF.get(t, "OTROS"), modo=mode))
    return trades, done, fails


# ============================== UI ==============================
def fmt_date(x):
    return "" if x is None or pd.isna(x) else pd.Timestamp(x).strftime("%Y-%m-%d")


def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


def main():
    st.title("SLY · ¿Dónde opera mejor la estrategia SS?")
    st.caption("Acierto de la estrategia SS según la zona de las EMAs 52/260 en la vela de la señal · todo el universo, por lotes")

    ss = st.session_state
    ss.setdefault("trades", {tf: [] for tf in TFS})
    ss.setdefault("tick", {tf: set() for tf in TFS})
    ss.setdefault("fails", [])
    ss.setdefault("next", 0)

    with st.sidebar:
        st.header("Lote")
        size = st.number_input("Tamaño de lote (acciones)", 50, 500, 500, 50)
        period = st.selectbox("Historial a bajar", ["max", "15y", "10y"], index=0,
                              help="Más historial = más operaciones y más regímenes de mercado. 'max' trae todo lo que tenga yfinance.")
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        st.header("Vista")
        tf = st.radio("Temporalidad", TFS, horizontal=True)
        mode = st.radio("Salida de la operación", list(MODES.keys()), format_func=lambda k: MODES[k],
                        help="Nueva: se sale cuando la línea MACD cruza hacia abajo su señal. Original: HA roja + histograma y RSI bajando.")
        comm = st.checkbox("Descontar comisión 0,1% por lado", value=False,
                           help="Tu Pine original no tiene comisión. Activalo para ver cómo cambia el resultado.")
        sectors = ["Todos"] + sorted(set(SECTOR_OF.values()) | {"OTROS"})
        sector = st.selectbox("Sector", sectors)

    n = len(TICKERS)

    def add(r):
        trades, done, f = r
        for k in TFS:
            ss.trades[k] += trades[k]
            ss.tick[k] |= done[k]
        ss.fails += f

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("▶ Escanear próximo lote"):
        lot = TICKERS[ss.next: ss.next + int(size)]
        if lot:
            bar = st.progress(0.0, text=f"Lote {ss.next + 1}–{ss.next + len(lot)} de {n}…")
            add(run_batch(lot, period, demo, lambda p: bar.progress(p)))
            ss.next += len(lot)
            bar.empty()
    if c2.button("⏩ Escanear todo lo que falta"):
        bar = st.progress(0.0, text="Escaneando…")
        while ss.next < n:
            lot = TICKERS[ss.next: ss.next + int(size)]
            add(run_batch(lot, period, demo))
            ss.next += len(lot)
            bar.progress(min(ss.next / n, 1.0))
        bar.empty()
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        add(run_batch(lot, period, demo))
    if c4.button("🗑 Reiniciar"):
        ss.trades = {k: [] for k in TFS}; ss.tick = {k: set() for k in TFS}; ss.fails = []; ss.next = 0
        st.rerun()

    st.progress(min(ss.next / n, 1.0),
                text=f"{min(ss.next, n)}/{n} procesados · {len(ss.tick[tf])} acciones con datos suficientes ({tf.lower()}) · {len(set(ss.fails))} sin datos")
    if not ss.trades[tf]:
        st.info("Tocá «Escanear próximo lote» para empezar.")
        return

    A0 = pd.DataFrame(ss.trades[tf])
    if sector != "Todos":
        A0 = A0[A0.sector == sector]
    A0 = A0.assign(ret=returns(A0, 0.1 if comm else 0.0))
    C0 = A0[A0.cerrada & (A0.zona > 0)]                 # ambas salidas (para comparar)
    A = A0[A0.modo == mode]
    C = A[A.cerrada & (A.zona > 0)]
    nopen = int((~A.cerrada & (A.zona > 0)).sum())
    nwarm = int((A.zona == 0).sum())

    tab1, tab2, tab3, tab4 = st.tabs(["📊 Acierto por zona", "🏷 Por acción", "🔎 Operaciones", "ℹ️ Notas"])

    with tab1:
        tab = zone_table(C)
        if tab.empty:
            st.info("Sin operaciones cerradas para esta selección.")
        else:
            st.write(f"Salida: **{MODES[mode]}** · **{len(C):,}** operaciones cerradas · {C.ticker.nunique()} acciones · {nopen} abiertas no contadas · "
                     f"{nwarm} excluidas por calentamiento de la EMA260")
            show = tab.drop(columns=["_k", "_lo", "_hi"])
            show_df(show, hide_index=True, column_config={
                "% Acierto": st.column_config.NumberColumn(format="%.1f"),
                "Ret. medio %": st.column_config.NumberColumn(format="%.2f"),
                "Mediana %": st.column_config.NumberColumn(format="%.2f"),
                "Prof. factor": st.column_config.NumberColumn(format="%.2f"),
                "Velas medias": st.column_config.NumberColumn(format="%.1f"),
                "Acierto 1ª mitad %": st.column_config.NumberColumn(format="%.1f"),
                "Acierto 2ª mitad %": st.column_config.NumberColumn(format="%.1f")})
            st.bar_chart(tab[tab._k > 0].set_index("Zona")[["% Acierto"]])
            st.markdown("**Conclusión (prudente):**")
            st.markdown(verdict(tab))
            st.caption("1ª/2ª mitad: la muestra se parte por fecha de señal; si el acierto de una zona cambia mucho entre mitades, "
                       "el resultado no es estable en el tiempo. «Acierto» no es rentabilidad: mirá también retorno medio, mediana y profit factor.")
            st.markdown("**Comparación de salidas (misma entrada, misma muestra de acciones):**")
            cmp_ = compare_modes(C0)
            show_df(cmp_, hide_index=True, column_config={c_: st.column_config.NumberColumn(format="%.2f") for c_ in cmp_.columns if c_ not in ("Zona",)})
            st.caption("Cambiar la salida cambia también qué operaciones se abren después (si sales antes, podés volver a entrar antes), "
                       "por eso las cantidades no coinciden entre salidas.")
            st.download_button("⬇ CSV", show.to_csv(index=False).encode("utf-8-sig"), f"sly_acierto_zonas_{tf.lower()}.csv", "text/csv")

    with tab2:
        if C.empty:
            st.info("Sin datos.")
        else:
            g = C.groupby(["ticker", "zona"]).agg(n=("ret", "size"), w=("ret", lambda s: (s > 0).sum())).reset_index()
            P = g.pivot(index="ticker", columns="zona", values=["n", "w"]).fillna(0)
            res = pd.DataFrame(index=P.index)
            for z in (1, 2, 3):
                nn = P[("n", z)] if ("n", z) in P else 0
                ww = P[("w", z)] if ("w", z) in P else 0
                res[f"Z{z} ops"] = nn.astype(int)
                res[f"Z{z} acierto %"] = np.where(nn > 0, ww / nn.replace(0, np.nan) * 100, np.nan)
            res["Ops total"] = res[[f"Z{z} ops" for z in (1, 2, 3)]].sum(axis=1)
            res["Sector"] = [SECTOR_OF.get(t, "OTROS") for t in res.index]
            res = res.sort_values("Ops total", ascending=False).reset_index().rename(columns={"ticker": "Ticker"})
            show_df(res, hide_index=True, height=560, column_config={
                f"Z{z} acierto %": st.column_config.NumberColumn(format="%.0f") for z in (1, 2, 3)})
            st.caption("Por acción hay pocas operaciones: usalo para ver dispersión, no para sacar conclusiones de un solo ticker.")

    with tab3:
        zsel = st.multiselect("Zona", [1, 2, 3], default=[1, 2, 3], format_func=lambda z: ZN[z])
        V = C[C.zona.isin(zsel)].sort_values("señal", ascending=False).head(1000).copy()
        for col in ("señal", "entrada", "salida"):
            V[col] = V[col].map(fmt_date)
        V["zona"] = V["zona"].map(lambda z: ZN[z])
        show_df(V[["ticker", "sector", "zona", "señal", "entrada", "salida", "px_ent", "px_sal", "ret", "velas"]]
                .rename(columns={"px_ent": "Px ent.", "px_sal": "Px sal.", "ret": "Ret %"}), hide_index=True, height=560)
        st.caption("Se muestran las 1000 más recientes.")

    with tab4:
        st.markdown(f"""
- **Qué mide:** para cada señal de entrada de tu estrategia SS, la zona se decide con el **cierre de la vela de la señal** respecto de las EMAs 52 y 260.
  Z1: debajo de la EMA260 · Z2: entre la EMA260 y la EMA52 (alcista igualmente) · Z3: sobre la EMA52 y la 260.
- **Salida:** por defecto la operación se cierra cuando la línea MACD (DEMA 12/26) **cruza hacia abajo** su línea de señal (9), evaluado al cierre de la vela y ejecutado en la apertura de la siguiente. Podés cambiar a la salida original (HA roja + histograma y RSI bajando) y comparar. No hay stop: si el MACD no cruza, la operación sigue abierta.
- **Acierto** = operaciones cerradas con ganancia / operaciones cerradas.
- **Semanal** se arma desde datos diarios (viernes) y usa solo semanas cerradas. Las señales de las primeras 260 velas se excluyen (EMA260 sin converger).
- **Intervalo de confianza 95% (Wilson):** rango plausible del acierto real dado el número de operaciones. Si dos zonas tienen intervalos que no se solapan, la diferencia probablemente no es azar.
- **Mínimo {MIN_N} operaciones por zona** para sacar conclusiones.
- **Límites que importan:**
  1. *Sesgo de supervivencia:* el universo son los tickers de HOY; las acciones que se hundieron o desaparecieron no están.
  2. *Operaciones correlacionadas:* muchas señales ocurren en las mismas semanas en distintas acciones (mercado común), así que la muestra efectiva es menor que el número de operaciones.
  3. *Cambio de régimen:* mirá si 1ª y 2ª mitad coinciden.
  4. *Sin comisión ni deslizamiento* por defecto (como tu Pine); sin stop, sin límite de capital.
  5. Una zona con mayor acierto no siempre es la más rentable: comparar retorno medio y profit factor.
- Fuente yfinance. Si un lote falla, usá «Reintentar fallidos». Informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
