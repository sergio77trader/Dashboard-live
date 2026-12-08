# -*- coding: utf-8 -*-
"""
SLY - ESTRATEGIA SS (Diario + Semanal) · RSI PRO  -  Scanner de acciones por lotes
Replica en Python la estrategia de TradingView 'SLY SS D+W RSI':
  Señal   : Heikin Ashi vira a verde + histograma MACD (DEMA 12/26/9) subiendo + RSI14 suavizado (DEMA 5) subiendo
  Semanal : solo cuenta si EMA52 > EMA260 (velas semanales)
  Entrada : señal + RSI PRO verde (RSI suavizado > 50) en esa temporalidad
  Salida  : RSI PRO de la temporalidad que abrió la operación pasa a rojo
Datos: yfinance (diario). La semana se arma desde el diario (viernes). Informativo, no es recomendación.
"""
import datetime as dt
import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:  # sin yfinance -> solo modo demo
    yf = None

st.set_page_config(page_title="SLY SS D+W · RSI", layout="wide")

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
COMM = 0.001          # 0,1% por lado (solo para las estadísticas de evidencia)
WARMUP_W = 400        # velas semanales mínimas para considerar fiable la EMA260 semanal
PERIOD = "10y"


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


def engine(df, bull_only, bear_longs=True):
    """df con Open/High/Low/Close. Devuelve señal, régimen alcista y RSI verde por vela."""
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    e52, e260 = ema(c, EMA_F), ema(c, EMA_S)
    macd = dema(c, MF) - dema(c, MS_)
    hist = macd - ema(macd, MSIG)
    rs = dema(rsi_wilder(c), RSI_SM)
    g = ha_green(o, h, l, c)
    bull = e52 > e260
    auth = bull if bull_only else (bull | (~bull & bear_longs))
    sig = auth & g & (~g.shift(1, fill_value=True)) & (hist > hist.shift(1)) & (rs > rs.shift(1))
    out = pd.DataFrame({"sig": sig.fillna(False), "bull": bull, "green": rs > 50, "rsi": rs, "e52": e52, "e260": e260})
    out["evt"] = out["sig"] & ~out["sig"].shift(1, fill_value=False)
    out["go"] = out["evt"] & out["green"]
    return out


def to_weekly(d):
    w = d.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    return w


def week_closed_mask(w, last_daily, today):
    """True por cada vela semanal ya cerrada (la ultima solo si su viernes ya paso o llego)."""
    ok = np.ones(len(w), dtype=bool)
    if len(w):
        lab = w.index[-1]
        ok[-1] = (last_daily >= lab) or (today > lab)
    return ok


def analyze(d, today=None, closed_only=True):
    """Analiza un ticker. d = OHLC diario. Devuelve dict con fila de tabla + trades."""
    d = d[["Open", "High", "Low", "Close"]].dropna().astype(float)
    if len(d) < 300:
        return None
    today = pd.Timestamp(today or dt.date.today())
    w = to_weekly(d)
    if closed_only:
        w = w[week_closed_mask(w, d.index[-1], today)]
    if len(w) < 60:
        return None
    ed = engine(d, bull_only=False)
    ew = engine(w, bull_only=True)

    # simulación sobre velas diarias, con el semanal "último cerrado antes de la semana en curso" (= [1] del Pine)
    idx = d.index
    wf = ew.copy()
    wf.index = w.index
    pos = np.searchsorted(w.index.values, idx.values, side="left") - 1   # ultimo viernes estrictamente anterior
    valid = pos >= 0
    wEvt = np.where(valid, wf["evt"].to_numpy()[np.clip(pos, 0, None)], False)
    wGrn = np.where(valid, wf["green"].to_numpy()[np.clip(pos, 0, None)], False)
    wGo = wEvt & wGrn
    dGo, dGrn = ed["go"].to_numpy(), ed["green"].to_numpy()
    o, c = d["Open"].to_numpy(), d["Close"].to_numpy()

    trades, owner, ent_i = [], None, None
    for i in range(len(idx)):
        if owner is not None:
            red = (not wGrn[i]) if owner == "W" else (not dGrn[i])
            if red and i + 1 < len(idx):
                trades.append(_trade(idx, o, ent_i, i + 1, owner, closed=True))
                owner = None
        if owner is None and i + 1 < len(idx):
            if wGo[i]:
                owner, ent_i = "W", i + 1
            elif dGo[i]:
                owner, ent_i = "D", i + 1
    if owner is not None:
        trades.append(_trade(idx, o, ent_i, len(idx) - 1, owner, closed=False, last_close=c[-1]))

    # ---- fila resumen ----
    w_evt_dates = w.index[ew["evt"].to_numpy()]
    w_go_dates = w.index[ew["go"].to_numpy()]
    d_evt_dates = d.index[ed["evt"].to_numpy()]
    d_go_dates = d.index[ed["go"].to_numpy()]
    lw = w_evt_dates[-1] if len(w_evt_dates) else None
    ld = d_evt_dates[-1] if len(d_evt_dates) else None
    lwg = w_go_dates[-1] if len(w_go_dates) else None
    ldg = d_go_dates[-1] if len(d_go_dates) else None
    cur = trades[-1] if trades and not trades[-1]["cerrada"] else None
    row = {
        "Precio": float(c[-1]),
        "Sem. alcista": bool(ew["bull"].iloc[-1]),
        "Sig. semanal": lw,
        "Sem. operable": bool(ew["green"].loc[lw]) if lw is not None else None,
        "RSI semanal": bool(ew["green"].iloc[-1]),
        "Sig. diaria": ld,
        "Dia operable": bool(ed["green"].loc[ld]) if ld is not None else None,
        "RSI diario": bool(ed["green"].iloc[-1]),
        "Diario alcista": bool(ed["bull"].iloc[-1]),
        "Posición": ("LONG " + cur["owner"]) if cur else "—",
        "Desde": cur["entrada"] if cur else None,
        "Ret. abierta %": cur["ret"] if cur else None,
        "Sem. barras": len(w),
        "Fecha dato": d.index[-1],
    }
    return {"row": row, "trades": trades}


def _trade(idx, o, i0, i1, owner, closed, last_close=None):
    p0 = o[i0]
    p1 = o[i1] if closed else last_close
    ret = ((p1 * (1 - COMM)) / (p0 * (1 + COMM)) - 1) * 100
    return {"owner": owner, "entrada": idx[i0], "salida": idx[i1] if closed else None,
            "px_ent": float(p0), "px_sal": float(p1), "ret": float(ret),
            "dias": int((idx[i1] - idx[i0]).days), "cerrada": closed}


# ============================== DATOS ==============================
def demo_ohlc(seed, n=2600):
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0004, 0.018, n)
    c = 100 * np.exp(np.cumsum(r))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.003, n))
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, n)))
    ix = pd.bdate_range(end=pd.Timestamp(dt.date.today()), periods=n)
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c}, index=ix)


def download_batch(tickers, demo=False):
    out, fails = {}, []
    if demo:
        for t in tickers:
            out[t] = demo_ohlc(abs(hash(t)) % (2 ** 32))
        return out, fails
    if yf is None:
        return out, list(tickers)
    try:
        raw = yf.download(list(tickers), period=PERIOD, interval="1d", auto_adjust=True,
                          group_by="ticker", threads=True, progress=False)
    except Exception:
        raw = None
    for t in tickers:
        try:
            if raw is None or raw.empty:
                raise ValueError
            x = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
            x = x[["Open", "High", "Low", "Close"]].dropna()
            x.index = pd.DatetimeIndex(x.index).tz_localize(None)
            if len(x) < 300:
                raise ValueError
            out[t] = x
        except Exception:
            fails.append(t)
    return out, fails


def run_batch(tickers, demo, closed_only):
    data, fails = download_batch(tickers, demo)
    rows, trs = {}, {}
    for t, d in data.items():
        try:
            r = analyze(d, closed_only=closed_only)
        except Exception:
            r = None
        if r is None:
            fails.append(t)
            continue
        r["row"]["Sector"] = SECTOR_OF.get(t, "OTROS")
        rows[t] = r["row"]
        trs[t] = r["trades"]
    return rows, trs, fails


# ============================== UI ==============================
def fmt_date(x):
    return "" if x is None or pd.isna(x) else pd.Timestamp(x).strftime("%Y-%m-%d")


def dot(v):
    return "" if v is None or (isinstance(v, float) and np.isnan(v)) else ("🟢 verde" if v else "🔴 rojo")


def build_table(rows):
    recs = []
    for t, r in rows.items():
        recs.append({
            "Ticker": t + ("*" if r["Sem. barras"] < WARMUP_W else ""),
            "Sector": r["Sector"],
            "Precio": r["Precio"],
            "Sem. EMA52>260": "ALCISTA" if r["Sem. alcista"] else "bajista",
            "Últ. señal semanal": fmt_date(r["Sig. semanal"]),
            "RSI en esa señal (S)": dot(r["Sem. operable"]),
            "RSI semanal hoy": dot(r["RSI semanal"]),
            "Últ. señal diaria": fmt_date(r["Sig. diaria"]),
            "RSI en esa señal (D)": dot(r["Dia operable"]),
            "RSI diario hoy": dot(r["RSI diario"]),
            "Posición estrategia": r["Posición"],
            "Desde": fmt_date(r["Desde"]),
            "Ret. abierta %": r["Ret. abierta %"],
            "_w": r["Sig. semanal"], "_d": r["Sig. diaria"],
        })
    return pd.DataFrame(recs)


def main():
    st.title("SLY · Estrategia SS (Diario + Semanal) · RSI PRO")
    st.caption("Señal semanal solo con EMA52 > EMA260 · entrada con RSI verde · salida con RSI rojo · por lotes")

    ss = st.session_state
    ss.setdefault("rows", {})
    ss.setdefault("trades", {})
    ss.setdefault("fails", [])
    ss.setdefault("next", 0)

    with st.sidebar:
        st.header("Lotes")
        size = st.number_input("Tamaño de lote", 10, 200, 50, 10)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        closed_only = st.checkbox("Solo semanas cerradas (como el Pine)", value=True)
        sectors = ["Todos"] + sorted(set(SECTOR_OF.values()) | {"OTROS"})
        sector = st.selectbox("Sector", sectors)
        st.header("Filtros")
        only_bull = st.checkbox("Solo EMA52 > EMA260 semanal", value=True)
        rs_w = st.selectbox("RSI semanal", ["Todos", "Verde", "Rojo"])
        rs_d = st.selectbox("RSI diario", ["Todos", "Verde", "Rojo"])
        only_pos = st.checkbox("Solo con posición abierta en la estrategia", value=False)
        recent = st.number_input("Señal (D o W) en los últimos N días (0 = sin filtro)", 0, 3650, 0, 5)

    n = len(TICKERS)
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("▶ Escanear próximo lote"):
        lot = TICKERS[ss.next: ss.next + int(size)]
        if lot:
            with st.spinner(f"Lote {ss.next + 1}–{ss.next + len(lot)} de {n}…"):
                r, t, f = run_batch(lot, demo, closed_only)
            ss.rows.update(r); ss.trades.update(t); ss.fails += f
            ss.next += len(lot)
    if c2.button("⏩ Escanear todos (por lotes)"):
        bar = st.progress(0.0)
        while ss.next < n:
            lot = TICKERS[ss.next: ss.next + int(size)]
            r, t, f = run_batch(lot, demo, closed_only)
            ss.rows.update(r); ss.trades.update(t); ss.fails += f
            ss.next += len(lot)
            bar.progress(min(ss.next / n, 1.0))
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        r, t, f = run_batch(lot, demo, closed_only)
        ss.rows.update(r); ss.trades.update(t); ss.fails += f
    if c4.button("🗑 Reiniciar"):
        ss.rows, ss.trades, ss.fails, ss.next = {}, {}, [], 0
        st.rerun()

    st.progress(min(ss.next / n, 1.0), text=f"{min(ss.next, n)}/{n} analizados · {len(ss.rows)} OK · {len(set(ss.fails))} sin datos")
    if not ss.rows:
        st.info("Tocá «Escanear próximo lote» para empezar.")
        return

    tab1, tab2, tab3, tab4 = st.tabs(["📋 Tabla", "📈 Evidencia (backtest simple)", "🔎 Operaciones", "ℹ️ Notas"])
    df = build_table(ss.rows)

    m = pd.Series(True, index=df.index)
    if sector != "Todos":
        m &= df["Sector"] == sector
    if only_bull:
        m &= df["Sem. EMA52>260"] == "ALCISTA"
    if rs_w != "Todos":
        m &= df["RSI semanal hoy"].str.contains("verde" if rs_w == "Verde" else "rojo")
    if rs_d != "Todos":
        m &= df["RSI diario hoy"].str.contains("verde" if rs_d == "Verde" else "rojo")
    if only_pos:
        m &= df["Posición estrategia"] != "—"
    if recent:
        lim = pd.Timestamp(dt.date.today()) - pd.Timedelta(days=int(recent))
        m &= (pd.to_datetime(df["_w"]) >= lim) | (pd.to_datetime(df["_d"]) >= lim)
    view = df[m].sort_values(["_w", "_d"], ascending=False, na_position="last")

    with tab1:
        st.write(f"**{len(view)}** de {len(df)} acciones cumplen los filtros")
        show = view.drop(columns=["_w", "_d"]).reset_index(drop=True)
        st.dataframe(show, use_container_width=True, hide_index=True, height=620,
                     column_config={"Precio": st.column_config.NumberColumn(format="%.2f"),
                                    "Ret. abierta %": st.column_config.NumberColumn(format="%.1f")})
        st.download_button("⬇ CSV", show.to_csv(index=False).encode("utf-8-sig"), "sly_ss_dw_acciones.csv", "text/csv")
        st.caption("* = menos de ~400 velas semanales: la EMA260 semanal todavía no es confiable.")

    with tab2:
        allt = [dict(t, ticker=k) for k, v in ss.trades.items() if (k in set(view["Ticker"].str.rstrip("*"))) for t in v]
        if not allt:
            st.info("Sin operaciones para los filtros actuales.")
        else:
            T = pd.DataFrame(allt)
            C = T[T["cerrada"]]
            for name, X in [("Todas", C), ("Entrada semanal (W)", C[C.owner == "W"]), ("Entrada diaria (D)", C[C.owner == "D"])]:
                if len(X):
                    st.markdown(f"**{name}** · {len(X)} operaciones cerradas")
                    a, b, c_, d_, e_ = st.columns(5)
                    a.metric("% ganadoras", f"{(X.ret > 0).mean() * 100:.0f}%")
                    b.metric("Retorno medio", f"{X.ret.mean():.1f}%")
                    c_.metric("Mediana", f"{X.ret.median():.1f}%")
                    d_.metric("Días medios", f"{X.dias.mean():.0f}")
                    gw, gl = X.ret[X.ret > 0].sum(), -X.ret[X.ret < 0].sum()
                    e_.metric("Profit factor", f"{gw / gl:.2f}" if gl > 0 else "∞")
            st.warning("Ojo: universo = tickers de HOY (sesgo de supervivencia), operaciones superpuestas entre acciones, "
                       "comisión 0,1% por lado, sin stop, sin límite de capital. Sirve para comparar W vs D, no como rendimiento esperado.")

    with tab3:
        pick = st.selectbox("Ticker", sorted(ss.trades.keys()))
        tr = pd.DataFrame(ss.trades.get(pick, []))
        if tr.empty:
            st.write("Sin operaciones en el historial descargado.")
        else:
            tr["entrada"] = tr["entrada"].map(fmt_date); tr["salida"] = tr["salida"].map(fmt_date)
            st.dataframe(tr.rename(columns={"owner": "Origen", "px_ent": "Px ent.", "px_sal": "Px sal.", "ret": "Ret %", "dias": "Días", "cerrada": "Cerrada"}),
                         use_container_width=True, hide_index=True)

    with tab4:
        st.markdown("""
- **Señal** = vela Heikin Ashi pasa a verde + histograma MACD (DEMA 12/26/9) sube + RSI14 suavizado (DEMA 5) sube. La **fecha** es la del cierre de esa vela (semanal: el viernes).
- **Semanal** solo cuenta con EMA52 > EMA260 semanal. **Diario** como en tu Pine (autoriza también rebotes en tendencia bajista).
- **RSI verde** = RSI suavizado > 50. La columna «RSI en esa señal» dice si la señal era operable; «RSI hoy» es el color actual.
- **Posición estrategia** = si la estrategia estaría dentro hoy (entrada la vela siguiente a la señal operable; salida cuando el RSI de la temporalidad de entrada pasa a rojo; semanal con prioridad).
- La semana se arma desde datos diarios (viernes). Con «solo semanas cerradas» se replica el `[1]` del Pine (sin repintar).
- Fuente yfinance: sin 4H, límites de pedidos; si un lote falla usá «Reintentar fallidos».
- Informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
