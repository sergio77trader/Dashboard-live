# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""
SLY · LABORATORIO DE HIPOTESIS (ciclo 2 · acciones)

Compara, con el mismo universo, ventanas y costos, estas ideas contra SPY y contra tu estrategia SS (benchmark del ciclo 1):
  H1  · SPY con filtro de tendencia (invertido solo si el cierre mensual supera su media de 10 meses)
  H2  · Momentum 12-1 en acciones (decil superior, igual peso, rebalanceo mensual)
  H2+F· H2 solo cuando H1 está «adentro»
  H3  · Señal SS solo en acciones del quintil superior de momentum 12-1 (cartera por riesgo 3×ATR)
Períodos: DISEÑO ≤ 2017 · VALIDACIÓN 2018–2023 · RESERVADO ≥ 2024 (oculto: usalo UNA sola vez).
Datos: yfinance (diario → semanal W-FRI, solo semanas cerradas). Informativo, no es recomendación de inversión.
"""
import datetime as dt
import zlib
import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:
    yf = None

st.set_page_config(page_title="SLY · Laboratorio de hipótesis", layout="wide")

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

# ============================== PARAMETROS ==============================
EMA_F, EMA_S = 52, 260
MF, MS_, MSIG = 12, 26, 9
RSI_LEN, RSI_SM = 14, 5
ATR_LEN = 14
CHUNK = 100
MIN_WEEKS = 120
ZN = {1: "Z1 · bajo EMA260", 2: "Z2 · entre EMA260 y EMA52", 3: "Z3 · sobre EMA52"}
# nombre -> (tipo, parámetro)
VARIANTS = {
    "S0 · sin stop": ("none", 0),
    "S1 · ATR×3 fijo": ("atr_fix", 3.0),
    "S2 · ATR×3 trailing": ("atr_trail", 3.0),
    "S3 · mínimo 10 velas (trailing)": ("struct", 10),
    "S4 · 15% fijo": ("pct", 15.0),
}
PERIODS = {"Diseño (≤2017)": (None, "2017-12-31"), "Validación (2018–2023)": ("2018-01-01", "2023-12-31"),
           "Reservado (≥2024)": ("2024-01-01", None)}
MIN_N = 30
BENCH_TICKERS = ("SPY",)
LEVERAGED = {"LABU", "SOXL", "SOXS", "FAZ", "FAS", "TNA", "TQQQ", "SQQQ", "UPRO", "SPXS", "SPXL", "YINN", "TMF", "SVXY",
             "TECL", "FNGU", "BITX", "SETH", "TSLL", "NVDL", "AMZU", "SSO", "UGL", "VIXY", "SH", "PSQ", "TBT", "TBF"}   # ETFs apalancados / inversos / volatilidad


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


def atr_wilder(h, l, c, n=ATR_LEN):
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    tr.iloc[0] = (h - l).iloc[0]
    return tr.ewm(alpha=1 / n, adjust=False).mean()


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
    flip = g & ~g.shift(1, fill_value=True)
    entry = (flip & (hist > hist.shift(1)) & (rs > rs.shift(1))).fillna(False)     # autorizado siempre (como tu Pine)
    xmacd = ((hist.shift(1) >= 0) & (hist < 0)).fillna(False)                       # ta.crossunder(macd, señal)
    zone = np.where(c < e260, 1, np.where(c < e52, 2, 3))
    return pd.DataFrame({"entry": entry, "xmacd": xmacd, "zone": zone, "atr": atr_wilder(h, l, c), "hist": hist}, index=x.index)


def simulate(x, ind, variant):
    """Orden al cierre → ejecución en la apertura siguiente. Stop dentro de la vela; hueco a la apertura."""
    kind, k = variant
    idx = x.index
    o, h, l, c = (x[col].to_numpy(float) for col in ("Open", "High", "Low", "Close"))
    atr, zon = ind["atr"].to_numpy(), ind["zone"].to_numpy()
    hst = ind["hist"].to_numpy()
    ent, ext = ind["entry"].to_numpy(), ind["xmacd"].to_numpy()
    llow = pd.Series(l).rolling(int(k)).min().to_numpy() if kind == "struct" else None
    trades, pos, p_in, p_out, e_i, sig_i, stop = [], False, False, False, None, None, np.nan
    seen = False
    n = len(idx)

    def close_trade(i, px, why):
        trades.append(_trade(idx, o, c, e_i, i, sig_i, zon, px, why, stop=stop, seen=seen, atr=atr,
                             path=(c[e_i:i].tolist() if kind == "none" else None)))

    for i in range(n):
        if p_in:                                                  # entrada pendiente: se llena a la apertura
            pos, e_i, p_in, seen = True, i, False, False
            if kind == "atr_fix" or kind == "atr_trail":
                stop = o[i] - k * atr[sig_i]
            elif kind == "struct":
                stop = llow[sig_i]
            elif kind == "pct":
                stop = o[i] * (1 - k / 100.0)
            else:
                stop = np.nan
        if p_out:                                                 # salida por señal pendiente: apertura
            close_trade(i, o[i], "señal")
            pos, p_out, stop = False, False, np.nan
        if pos and not np.isnan(stop) and l[i] <= stop:           # stop tocado dentro de la vela
            close_trade(i, min(o[i], stop), "stop")
            pos, p_out, stop = False, False, np.nan
        if pos:                                                   # cierre de la vela: actualizar trailing y evaluar salida
            if hst[i] >= 0:
                seen = True
            if kind == "atr_trail":
                stop = max(stop, c[i] - k * atr[i])
            elif kind == "struct" and not np.isnan(llow[i]):
                stop = max(stop, llow[i]) if not np.isnan(stop) else llow[i]
            if not p_out and ext[i]:
                p_out = True
        if not pos and not p_in and ent[i]:
            p_in, sig_i = True, i
    if pos:
        trades.append(_trade(idx, o, c, e_i, n - 1, sig_i, zon, c[-1], "abierta", closed=False, seen=seen, atr=atr))
    return trades


def _trade(idx, o, c, i0, i1, sig_i, zon, px_out, why, closed=True, stop=np.nan, seen=False, atr=None, path=None):
    return {"atr_sig": float(atr[sig_i]), "px_sig": float(c[sig_i]), "path": path, "hist_pos": bool(seen), "gap_ent": float((o[i0] / c[sig_i] - 1) * 100), "gap_sal": float((px_out / c[i1 - 1] - 1) * 100) if i1 > 0 else np.nan,
            "nivel_stop": None if stop != stop else float(stop), "zona": 0 if sig_i < EMA_S else int(zon[sig_i]), "señal": idx[sig_i], "entrada": idx[i0],
            "salida": idx[i1] if closed else None, "px_ent": float(o[i0]), "px_sal": float(px_out),
            "velas": int(i1 - i0), "cerrada": closed, "motivo": why}


def analyze(d, today=None):
    d = d[["Open", "High", "Low", "Close"]].dropna().astype(float)
    today = pd.Timestamp(today or dt.date.today())
    w = drop_open_week(to_weekly(d), d.index[-1], today)
    if len(w) < MIN_WEEKS:
        return None
    ind = indicators(w)
    return {name: simulate(w, ind, v) for name, v in VARIANTS.items()}


# ============================== ESTADISTICA ==============================
def returns(T, comm):
    c = comm / 100.0
    return ((T["px_sal"] * (1 - c)) / (T["px_ent"] * (1 + c)) - 1) * 100


def trimmed_mean(r, q=0.01):
    if len(r) < 20:
        return r.mean() if len(r) else np.nan
    lo, hi = r.quantile(q), r.quantile(1 - q)
    return r[(r >= lo) & (r <= hi)].mean()


def metrics(X):
    n = len(X)
    if n == 0:
        return {"Ops": 0}
    r = X.ret
    gw, gl = r[r > 0].sum(), -r[r < 0].sum()
    return {"Ops": n, "% Acierto": (r > 0).mean() * 100, "Ret. medio %": r.mean(),
            "Ret. medio sin 1% extremos": trimmed_mean(r), "Mediana %": r.median(),
            "Prof. factor": (gw / gl) if gl > 0 else np.inf, "Percentil 5 %": r.quantile(0.05),
            "Peor op. %": r.min(), "% salidas por stop": (X.motivo == "stop").mean() * 100,
            "Velas medias": X.velas.mean()}


def in_period(T, key):
    a, b = PERIODS[key]
    m = pd.Series(True, index=T.index)
    if a:
        m &= T["señal"] >= pd.Timestamp(a)
    if b:
        m &= T["señal"] <= pd.Timestamp(b)
    return T[m]


def variant_table(C, periods):
    rows = []
    for per in periods:
        P = in_period(C, per)
        for v in VARIANTS:
            m = metrics(P[P.variante == v])
            rows.append({"Período": per, "Variante": v, **m})
    return pd.DataFrame(rows)


def zone_table(X):
    rows = []
    for key, Z in [(1, X[X.zona == 1]), (2, X[X.zona == 2]), (3, X[X.zona == 3]), (0, X)]:
        rows.append({"Zona": "TOTAL" if key == 0 else ZN[key], **metrics(Z)})
    return pd.DataFrame(rows)



# ============================== CARTERA ==============================
def portfolio_sim(T, capital, risk_pct, max_pos, max_w, comm, mode):
    """Simula la cartera semana a semana con las operaciones S0 (sin stop).
    mode 'riesgo': tamaño = riesgo% del capital / (3×ATR). mode 'igual': capital/max_pos por posición.
    Si hay más señales que lugares libres, entran primero las de menor ATR/precio. Mark-to-market semanal."""
    c = comm / 100.0
    T = T.copy()
    T["prio"] = T["atr_sig"] / T["px_sig"]
    T = T.sort_values(["entrada", "prio"])
    by_entry = {d: g for d, g in T.groupby("entrada")}
    weeks = pd.date_range(T["entrada"].min(), T["salida"].max(), freq="7D")
    pos, cash, eq_prev = {}, float(capital), float(capital)
    eqs, npos, taken, skipped = [], [], 0, 0
    for d in weeks:
        for pid in [p for p, q in pos.items() if q["salida"] <= d]:
            q = pos.pop(pid)
            cash += q["sh"] * q["px_sal"] * (1 - c)
        g = by_entry.get(d)
        if g is not None:
            for pid, tr in zip(g.index, g.itertuples()):
                if len(pos) >= max_pos:
                    skipped += 1
                    continue
                if mode == "riesgo":
                    sh = (risk_pct / 100.0) * eq_prev / (3.0 * tr.atr_sig)
                else:
                    sh = eq_prev / max_pos / tr.px_ent
                sh = min(sh, (max_w / 100.0) * eq_prev / tr.px_ent)
                cost = sh * tr.px_ent * (1 + c)
                if cost > cash:
                    sh, cost = cash / (tr.px_ent * (1 + c)), cash
                if sh * tr.px_ent < 0.001 * eq_prev:
                    skipped += 1
                    continue
                cash -= cost
                pos[pid] = {"sh": sh, "ent": tr.entrada, "salida": tr.salida, "px_sal": tr.px_sal, "path": tr.path}
                taken += 1
        v = cash
        for q in pos.values():
            k = min(max((d - q["ent"]).days // 7, 0), len(q["path"]) - 1)
            v += q["sh"] * q["path"][k]
        eqs.append(v)
        npos.append(len(pos))
        eq_prev = v
    eq = pd.Series(eqs, index=weeks)
    return eq, {"tomadas": taken, "salteadas": skipped, "posiciones medias": float(np.mean(npos))}


def equity_stats(eq):
    eq = eq.dropna()
    if len(eq) < 10 or eq.iloc[0] <= 0:
        return {}
    yrs = (len(eq) - 1) / 52.0
    r = eq.pct_change().dropna()
    dd = eq / eq.cummax() - 1
    cagr = ((eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    return {"Retorno total %": (eq.iloc[-1] / eq.iloc[0] - 1) * 100, "Retorno anual %": cagr,
            "Drawdown máx. %": dd.min() * 100, "Calmar": (cagr / abs(dd.min() * 100)) if dd.min() < 0 else np.nan,
            "Volat. anual %": r.std() * np.sqrt(52) * 100, "Retorno/Volat.": (r.mean() * 52) / (r.std() * np.sqrt(52)) if r.std() > 0 else np.nan,
            "Años": yrs}

# ============================== DATOS ==============================
def demo_ohlc(seed, n=2600):
    rng = np.random.default_rng(seed)
    drift = 0.0006 * np.sin(np.arange(n) / 260.0)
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
                if len(x) < 600:
                    raise ValueError
                out[t] = x
            except Exception:
                fails.append(t)
        if progress:
            progress(min(k + CHUNK, len(tickers)) / len(tickers))
    return out, fails


def run_batch(tickers, period, demo, progress=None):
    data, fails = download(tickers, period, demo, progress)
    trades, done, bench = [], set(), {}
    for t, d in data.items():
        if t in BENCH_TICKERS:
            try:
                bench[t] = drop_open_week(to_weekly(d[["Open", "High", "Low", "Close"]].dropna().astype(float)), d.index[-1],
                                          pd.Timestamp(dt.date.today()))["Close"]
            except Exception:
                pass
        try:
            r = analyze(d)
        except Exception:
            r = None
        if r is None:
            fails.append(t)
            continue
        done.add(t)
        for v, trs in r.items():
            for tr in trs:
                trades.append(dict(tr, ticker=t, sector=SECTOR_OF.get(t, "OTROS"), variante=v))
    return trades, done, fails, bench



# ============================== LABORATORIO DE HIPOTESIS ==============================
VARIANTS = {"S0 · sin stop": ("none", 0)}      # solo se necesita la estrategia base (sin stop)
S0_NAME = "S0 · sin stop"
SMA_M = 10            # H1: media de 10 meses del SPY
TOP_DEC = 0.10        # H2: decil superior de momentum
MOM_PCT = 0.80        # H3: la señal SS solo vale si la acción está en el quintil superior de momentum
MIN_ELIG = 100        # mínimo de acciones elegibles para operar un mes / una semana
PCFG = {"Diseño (≤2017)": (None, "2017-12-31"), "Validación (2018–2023)": ("2018-01-01", "2023-12-31"),
        "Reservado (≥2024)": ("2024-01-01", None)}
N_TESTS_PREV = 9      # configuraciones probadas en el ciclo 1 (ver bitácora)


def week_close(d, today=None):
    d = d[["Open", "High", "Low", "Close"]].dropna().astype(float)
    w = drop_open_week(to_weekly(d), d.index[-1], pd.Timestamp(today or dt.date.today()))
    return w["Close"]


def scan(tickers, period, demo, progress=None):
    data, fails = download(tickers, period, demo, progress)
    trades, closes, done = [], {}, set()
    for t, d in data.items():
        try:
            r = analyze(d)
            cl = week_close(d)
        except Exception:
            r = None
        if r is None or len(cl) < MIN_WEEKS:
            fails.append(t)
            continue
        done.add(t)
        closes[t] = cl
        for tr in r[S0_NAME]:
            trades.append(dict(tr, ticker=t, sector=SECTOR_OF.get(t, "OTROS")))
    return trades, closes, done, fails


# ---------- panel y momentum ----------
def build_panel(closes):
    P = pd.DataFrame(closes).sort_index()
    return P.ffill(limit=3)


def month_panel(P):
    last = P.index.to_series().groupby(P.index.to_period("M")).max()
    Pm = P.loc[last.values]
    Pm.index = last.index                      # PeriodIndex mensual
    return Pm


def mom_weekly(P):
    """Momentum 12-1 en semanas: retorno de hace 52 a hace 4 semanas (solo datos pasados)."""
    return P.shift(4) / P.shift(52) - 1


def mom_rank_weekly(P):
    m = mom_weekly(P)
    n = m.notna().sum(axis=1)
    r = m.rank(axis=1, pct=True)
    return r.where(n >= MIN_ELIG)


# ---------- H1, H2 (retornos mensuales, PeriodIndex) ----------
def spy_returns(Pm, spy="SPY"):
    return (Pm[spy].shift(-1) / Pm[spy] - 1).shift(1).dropna()      # retorno del mes t = de t-1 a t


def h1_returns(Pm, comm, spy="SPY", n=SMA_M):
    c = comm / 100.0
    px = Pm[spy]
    sma = px.rolling(n).mean()
    on = (px > sma) & sma.notna()                                          # decisión al cierre del mes t
    nxt = px.shift(-1) / px - 1
    out, prev = {}, False
    for i in range(len(px) - 1):
        if np.isnan(sma.iloc[i]):
            continue
        cost = c if bool(on.iloc[i]) != prev else 0.0
        out[px.index[i + 1]] = (nxt.iloc[i] if on.iloc[i] else 0.0) - cost
        prev = bool(on.iloc[i])
    return pd.Series(out), on


def h2_returns(Pm, comm, top=TOP_DEC, min_elig=MIN_ELIG, filt=None, side="top"):
    """Momentum 12-1 mensual: se compra el decil superior (igual peso) al cierre del mes t y se mantiene un mes.
    Rotación y costos: se vende lo que sale y se compra lo que entra. filt: Series bool (True = invertir)."""
    c = comm / 100.0
    score = Pm.shift(1) / Pm.shift(12) - 1
    nxt = Pm.shift(-1) / Pm - 1
    rets, turn, nelig, prev = {}, {}, {}, set()
    for i in range(12, len(Pm) - 1):
        d = Pm.index[i]
        s = score.iloc[i].dropna()
        s = s[Pm.iloc[i].reindex(s.index).notna()]
        if len(s) < min_elig:
            continue
        if filt is not None and not bool(filt.get(d, False)):
            cost = c if prev else 0.0                       # salir de todo
            rets[Pm.index[i + 1]] = -cost
            turn[Pm.index[i + 1]] = 1.0 if prev else 0.0
            nelig[Pm.index[i + 1]] = len(s)
            prev = set()
            continue
        k = max(int(round(len(s) * top)), 5)
        sel = set((s.nlargest(k) if side == "top" else s.nsmallest(k)).index)
        if prev:
            f = 1 - len(sel & prev) / k
            cost, tr = 2 * f * c, f
        else:
            cost, tr = c, 1.0
        r = nxt.iloc[i][list(sel)].fillna(0).mean()      # dato faltante = 0 (sin mirar el futuro para elegir)
        rets[Pm.index[i + 1]] = r - cost
        turn[Pm.index[i + 1]] = tr
        nelig[Pm.index[i + 1]] = len(s)
        prev = sel
    return pd.Series(rets), pd.Series(turn), pd.Series(nelig)


def ew_returns(Pm, min_elig=MIN_ELIG):
    """Referencia: TODAS las acciones elegibles del mes, igual peso, sin costos. Absorbe el sesgo de supervivencia del universo:
    lo que una selección (momentum) rinde por encima de esto es la parte que no se explica por 'haber elegido sobrevivientes'."""
    score = Pm.shift(1) / Pm.shift(12) - 1
    nxt = Pm.shift(-1) / Pm - 1
    out = {}
    for i in range(12, len(Pm) - 1):
        ok = score.iloc[i].notna() & Pm.iloc[i].notna()
        if ok.sum() < min_elig:
            continue
        out[Pm.index[i + 1]] = nxt.iloc[i][ok].fillna(0).mean()
    return pd.Series(out)


def eq_to_monthly_returns(eq):
    m = eq.groupby(eq.index.to_period("M")).last()
    return m.pct_change().dropna()


# ---------- estadística mensual ----------
def stats_m(r, bench=None, ew=None):
    r = r.dropna()
    if len(r) < 12:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / 12.0
    dd = (eq / eq.cummax().clip(lower=1.0) - 1).min() * 100
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    vol = r.std() * np.sqrt(12) * 100
    out = {"Retorno anual %": cagr, "Drawdown máx. %": dd, "Volat. anual %": vol,
           "Retorno/Volat.": (r.mean() * 12 * 100) / vol if vol > 0 else np.nan,
           "Calmar": cagr / abs(dd) if dd < 0 else np.nan, "Meses": len(r)}
    if bench is not None:
        ex = (r - bench.reindex(r.index)).dropna()
        if len(ex) > 12 and ex.std() > 0:
            out["t exceso vs SPY"] = ex.mean() / (ex.std() / np.sqrt(len(ex)))
    if ew is not None:
        ex = (r - ew.reindex(r.index)).dropna()
        if len(ex) > 12 and ex.std() > 0:
            out["Exceso vs EW % anual"] = ex.mean() * 12 * 100
            out["t exceso vs EW"] = ex.mean() / (ex.std() / np.sqrt(len(ex)))
    return out


def cut(r, per, start):
    a, b = PCFG[per]
    lo = pd.Period(max(pd.Timestamp(a) if a else pd.Timestamp("1900-01-01"), start), "M")
    s = r[r.index >= lo]
    if b:
        s = s[s.index <= pd.Period(b, "M")]
    return s


# ---------- H3 ----------
def tag_momentum(T, rank_w):
    st_ = rank_w.stack()
    idx = pd.MultiIndex.from_arrays([pd.to_datetime(T["señal"]), T["ticker"]])
    T = T.copy()
    T["mom_pct"] = st_.reindex(idx).values
    return T


# ============================== UI ==============================
def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


NUMF = ["Retorno anual %", "Drawdown máx. %", "Volat. anual %", "Retorno/Volat.", "Calmar", "t exceso vs SPY", "Exceso vs EW % anual", "t exceso vs EW", "Rotación mensual"]


def main():
    st.title("SLY · Laboratorio de hipótesis (acciones · mensual/semanal)")
    st.caption("Ciclo 2 · H1 filtro de tendencia · H2 momentum 12-1 · H3 señal SS solo en líderes de momentum · todo contra SPY y contra SS")
    ss = st.session_state
    ss.setdefault("trades", [])
    ss.setdefault("closes", {})
    ss.setdefault("tick", set())
    ss.setdefault("fails", [])
    ss.setdefault("next", 0)

    with st.sidebar:
        size = st.number_input("Tamaño de lote (acciones)", 50, 500, 500, 50)
        period = st.selectbox("Historial a bajar", ["max", "15y", "10y"], index=0)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        comm = st.checkbox("Descontar comisión 0,1% por lado", value=True,
                           help="Importante en estrategias que rotan cada mes.")
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False,
                             help="Solo UNA vez, con la hipótesis ya elegida en Diseño y Validación.")
        st.header("Cartera SS (H3 y referencia)")
        cap = st.number_input("Capital inicial (USD)", 1000, 10000000, 100000, 1000)
        rk = st.number_input("Riesgo por operación (% del capital)", 0.1, 5.0, 0.5, 0.1)
        mp = st.number_input("Máximo de posiciones simultáneas", 5, 100, 40, 1)
        mw = st.number_input("Tope por posición (% del capital)", 2.0, 50.0, 10.0, 1.0)

    n = len(TICKERS)

    def add(r):
        trades, closes, done, f = r
        ss.trades += trades
        ss.closes.update(closes)
        ss.tick |= done
        ss.fails += f

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("▶ Escanear próximo lote"):
        lot = TICKERS[ss.next: ss.next + int(size)]
        if lot:
            bar = st.progress(0.0, text=f"Lote {ss.next + 1}–{ss.next + len(lot)} de {n}…")
            add(scan(lot, period, demo, lambda p: bar.progress(p)))
            ss.next += len(lot)
            bar.empty()
    if c2.button("⏩ Escanear todo lo que falta"):
        bar = st.progress(0.0, text="Escaneando…")
        while ss.next < n:
            lot = TICKERS[ss.next: ss.next + int(size)]
            add(scan(lot, period, demo))
            ss.next += len(lot)
            bar.progress(min(ss.next / n, 1.0))
        bar.empty()
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        add(scan(lot, period, demo))
    if c4.button("🗑 Reiniciar"):
        ss.trades, ss.closes, ss.tick, ss.fails, ss.next = [], {}, set(), [], 0
        st.rerun()

    st.progress(min(ss.next / n, 1.0), text=f"{min(ss.next, n)}/{n} procesados · {len(ss.tick)} acciones con datos suficientes · "
                                           f"{len(set(ss.fails))} sin datos")
    if "SPY" not in ss.closes or len(ss.closes) < MIN_ELIG:
        st.info("Escaneá todos los lotes (hace falta SPY y al menos 100 acciones con historia).")
        return

    cl = {t: s for t, s in ss.closes.items() if t not in LEVERAGED or t == "SPY"}
    P = build_panel(cl)
    Pm = month_panel(P)
    c_ = 0.1 if comm else 0.0

    # --- series mensuales
    R = {}
    R["SPY comprar y mantener"] = spy_returns(Pm)
    h1, on = h1_returns(Pm, c_)
    R["H1 · SPY con filtro de tendencia"] = h1
    on_d = on.copy()
    h2, turn, nel = h2_returns(Pm.drop(columns=["SPY"]), c_)
    R["H2 · Momentum 12-1 (decil superior)"] = h2
    h2f, turnf, _ = h2_returns(Pm.drop(columns=["SPY"]), c_, filt=on_d)
    R["H2+F · Momentum con filtro de tendencia"] = h2f
    ew = ew_returns(Pm.drop(columns=["SPY"]))
    R["EW · todas las acciones elegibles (referencia)"] = ew
    lo_, _, _ = h2_returns(Pm.drop(columns=["SPY"]), c_, side="bottom")
    R["Diagnóstico · decil inferior de momentum"] = lo_

    A = pd.DataFrame(ss.trades)
    A = A[A.cerrada & (A.zona > 0) & ~A.ticker.isin(LEVERAGED) & A.path.notna()]
    rank_w = mom_rank_weekly(P.drop(columns=["SPY"]))
    A = tag_momentum(A, rank_w)
    yr = A.groupby(pd.to_datetime(A["entrada"]).dt.year)["ticker"].nunique()
    ok = yr[yr >= MIN_ELIG]
    y0 = int(ok.index[0]) if len(ok) else int(yr.index[0])
    A = A[pd.to_datetime(A["entrada"]) >= pd.Timestamp(f"{y0}-01-01")]
    A = A.assign(ret=returns(A, c_))
    info = {}
    for name, X in (("SS · todas las señales (benchmark)", A), ("H3 · SS solo en líderes de momentum", A[A.mom_pct >= MOM_PCT])):
        if len(X) >= 50:
            eq, inf = portfolio_sim(X, cap, rk, int(mp), mw, c_, "riesgo")
            R[name] = eq_to_monthly_returns(eq)
            info[name] = inf

    starts = [s.index[0].to_timestamp() for s in R.values() if len(s)]
    start = max(starts)
    pers = [p for p in PCFG if unlock or not p.startswith("Reservado")]
    spy_r = R["SPY comprar y mantener"]
    rows, curves = [], {}
    for per in pers:
        for name, r in R.items():
            rc = cut(r, per, start)
            if len(rc) < 24:
                continue
            is_ref = name.startswith(("SPY", "EW"))
            row = {"Período": per, "Estrategia": name, **stats_m(rc, None if name.startswith("SPY") else spy_r, None if is_ref else ew)}
            if name.startswith("H2 ·"):
                row["Rotación mensual"] = float(turn.reindex(rc.index).mean())
            if name.startswith("H2+F"):
                row["Rotación mensual"] = float(turnf.reindex(rc.index).mean())
            rows.append(row)
            curves[(per, name)] = (1 + rc).cumprod()
    st.write(f"Ventana común desde **{start.strftime('%Y-%m')}** (primer mes en que todas las estrategias son operables con ≥{MIN_ELIG} acciones) · "
             f"{len(P.columns) - 1} acciones · hipótesis nuevas probadas: **4** (H1, H2, H2+F, H3) + {N_TESTS_PREV} del ciclo 1 = **{N_TESTS_PREV + 4}** pruebas")
    if not unlock:
        st.info("🔒 El período RESERVADO está oculto. Elegí primero con Diseño y Validación.")
    if rows:
        tb = pd.DataFrame(rows)
        show_df(tb, hide_index=True, column_config={c: st.column_config.NumberColumn(format="%.2f") for c in NUMF})
        st.download_button("⬇ CSV", tb.to_csv(index=False).encode("utf-8-sig"), "sly_hipotesis.csv", "text/csv")
        for per in pers:
            cs = {nm: curves[(p_, nm)] for (p_, nm) in curves if p_ == per}
            if cs:
                st.caption(f"Crecimiento de 1 USD (escala logarítmica) · {per}")
                df_c = pd.DataFrame({k: v.rename(lambda p: p.to_timestamp()) for k, v in cs.items()})
                try:
                    import altair as alt
                    lg = df_c.reset_index().melt(df_c.index.name or "index", var_name="Estrategia", value_name="Capital")
                    lg = lg.rename(columns={lg.columns[0]: "Fecha"})
                    st.altair_chart(alt.Chart(lg).mark_line().encode(
                        x=alt.X("Fecha:T", title=None), y=alt.Y("Capital:Q", scale=alt.Scale(type="log"), title="Capital (log)"),
                        color="Estrategia:N"), use_container_width=True)
                except Exception:
                    st.line_chart(np.log10(df_c))
    st.markdown("""
**Cómo leerlo.** El criterio de éxito se fijó antes de mirar: una hipótesis solo pasa si en **Diseño y Validación** (a) su retorno por unidad de riesgo
supera a SPY y al benchmark SS y (b) el `t exceso vs EW` (y vs SPY) es claramente mayor que 2 en ambos períodos (con tantas pruebas, mejor ≥ 3). Después, y una sola vez, el Reservado.

- **H1** invierte en SPY solo cuando cierra el mes por encima de su media de 10 meses; si no, efectivo (sin rendimiento).
- **H2** compra el decil con mayor retorno de los últimos 12 meses sin contar el último (momentum 12-1), igual peso, rebalanceo mensual. Costo: 0,1% por lado sobre lo que rota.
- **H2+F** es H2 pero en efectivo cuando H1 dice «fuera».
- **EW (referencia)** es el promedio de todas las acciones elegibles: absorbe el sesgo de supervivencia del universo. **Lo que cuenta de H2 es el «Exceso vs EW»**, no el exceso contra SPY.
- **Decil inferior** es solo un diagnóstico (no es una hipótesis): si el decil superior no rinde más que el inferior, no hay efecto momentum.
- **H3** usa tu señal SS, pero solo si la acción está en el 20% de mayor momentum 12-1 de la semana de la señal. Misma cartera por riesgo (3×ATR) que la referencia SS.
- Estadísticas mensuales para todas (el drawdown intramensual no se ve). El `t exceso` ignora autocorrelación: es orientativo.

**Límites.** Sesgo de supervivencia (tickers de hoy; infla sobre todo momentum en las décadas viejas) · sin slippage ni impuestos · el efectivo no rinde · universo de ~500 nombres grandes/medianos
(el efecto momentum suele ser más fuerte en el universo amplio) · datos faltantes = retorno 0 · informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
