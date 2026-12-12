# -*- coding: utf-8 -*-
"""
SLY · LABORATORIO DE STOPS (acciones, semanal, por lotes)

Base: tu estrategia SS (long only)
  Entrada : Heikin Ashi vira a verde + histograma MACD (DEMA 12/26/9) subiendo + RSI14 suavizado (DEMA 5) subiendo
  Salida  : cruce bajista del MACD (o el stop, lo que ocurra primero)
  Orden al cierre de la vela, ejecución en la apertura de la siguiente. Los stops se ejecutan DENTRO de la vela
  (si el mínimo toca el nivel) y, si la vela abre por debajo, a la apertura (hueco).

Variantes de stop comparadas (cantidad fija y chica a propósito: cada variante probada cuenta como una prueba más):
  S0 sin stop · S1 ATR×3 fijo · S2 ATR×3 trailing · S3 mínimo de 10 velas (trailing) · S4 15% fijo

Períodos (por fecha de la señal) para evitar engañarse a uno mismo:
  DISEÑO ≤ 2017 · VALIDACIÓN 2018–2023 · RESERVADO ≥ 2024 (oculto hasta que lo pidas: usalo UNA sola vez, al final)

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

st.set_page_config(page_title="SLY · Laboratorio de stops", layout="wide")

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


# ============================== UI ==============================
def fmt_date(x):
    return "" if x is None or pd.isna(x) else pd.Timestamp(x).strftime("%Y-%m-%d")


def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


NUMCFG = {c: st.column_config.NumberColumn(format="%.2f") for c in
          ["% Acierto", "Ret. medio %", "Ret. medio sin 1% extremos", "Mediana %", "Prof. factor", "Percentil 5 %",
           "Peor op. %", "% salidas por stop", "Velas medias"]}


def main():
    st.title("SLY · Laboratorio de stops (acciones · semanal)")
    st.caption("Estrategia SS con salida por cruce de MACD + variantes de stop · períodos diseño / validación / reservado")

    ss = st.session_state
    ss.setdefault("trades", [])
    ss.setdefault("tick", set())
    ss.setdefault("fails", [])
    ss.setdefault("next", 0)
    ss.setdefault("bench", {})

    with st.sidebar:
        st.header("Lote")
        size = st.number_input("Tamaño de lote (acciones)", 50, 500, 500, 50)
        period = st.selectbox("Historial a bajar", ["max", "15y", "10y"], index=0)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        st.header("Vista")
        comm = st.checkbox("Descontar comisión 0,1% por lado", value=False)
        sectors = ["Todos"] + sorted(set(SECTOR_OF.values()) | {"OTROS"})
        sector = st.selectbox("Sector", sectors)
        no_lev = st.checkbox("Excluir ETFs apalancados/inversos", value=True,
                             help="LABU, SOXL, SOXS, FAZ, TNA, TQQQ, SQQQ, TMF, YINN, VIXY, SH, PSQ, TBT, etc.: pierden valor por decaimiento y no son comparables con acciones.")
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False,
                             help="Usalo UNA sola vez, cuando ya hayas elegido qué stop te interesa con diseño y validación. "
                                  "Si lo mirás varias veces y ajustás, deja de ser una prueba limpia.")

    n = len(TICKERS)

    def add(r):
        trades, done, f, bench = r
        ss.bench.update(bench)
        ss.trades += trades
        ss.tick |= done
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
        ss.trades, ss.tick, ss.fails, ss.next, ss.bench = [], set(), [], 0, {}
        st.rerun()

    st.progress(min(ss.next / n, 1.0), text=f"{min(ss.next, n)}/{n} procesados · {len(ss.tick)} acciones con datos suficientes · "
                                           f"{len(set(ss.fails))} sin datos")
    if not ss.trades:
        st.info("Tocá «Escanear próximo lote» para empezar.")
        return

    A = pd.DataFrame(ss.trades)
    if no_lev:
        A = A[~A.ticker.isin(LEVERAGED)]
    if sector != "Todos":
        A = A[A.sector == sector]
    A = A.assign(ret=returns(A, 0.1 if comm else 0.0))
    C = A[A.cerrada & (A.zona > 0)]
    pers = [p for p in PERIODS if unlock or not p.startswith("Reservado")]

    tab1, tab2, tab3, tab5, tab6, tab4 = st.tabs(["⚖️ Comparar stops", "🗺 Por zona", "🔎 Operaciones", "🩸 Peores operaciones", "💼 Cartera", "ℹ️ Notas"])
    with tab1:
        st.write(f"**{len(C):,}** operaciones cerradas en total · {C.ticker.nunique()} acciones · "
                 f"variantes probadas: **{len(VARIANTS)}** (cada una cuenta como una prueba)")
        if not unlock:
            st.info("🔒 El período RESERVADO está oculto. Elegí primero tu candidato con Diseño y Validación.")
        S0 = C[C.variante == list(VARIANTS)[0]]
        if len(S0):
            nz = S0[~S0.hist_pos]
            st.caption(f"Diagnóstico S0: {len(nz)/len(S0)*100:.1f}% de las operaciones nunca tuvieron histograma MACD ≥ 0 mientras estuvieron abiertas "
                       f"(sin ese paso previo no puede darse el cruce bajista; retorno medio de ese grupo: {nz.ret.mean():.2f}% vs "
                       f"{S0[S0.hist_pos].ret.mean():.2f}% del resto).")
        vt = variant_table(C, pers)
        show_df(vt, hide_index=True, height=520, column_config=NUMCFG)
        st.download_button("⬇ CSV", vt.to_csv(index=False).encode("utf-8-sig"), "sly_lab_stops.csv", "text/csv")
        st.caption("Un stop casi siempre baja el % de acierto (corta operaciones que habrían revertido). Lo que se busca es que baje "
                   "la cola de pérdidas (Percentil 5, Peor op.) sin destruir el retorno medio recortado ni el profit factor, "
                   "y que eso pase en Diseño Y en Validación.")

    with tab2:
        v = st.selectbox("Variante", list(VARIANTS.keys()))
        per = st.selectbox("Período", pers)
        X = in_period(C[C.variante == v], per)
        zt = zone_table(X)
        show_df(zt, hide_index=True, column_config=NUMCFG)
        st.caption(f"Mínimo {MIN_N} operaciones por celda para sacar conclusiones.")

    with tab3:
        v3 = st.selectbox("Variante ", list(VARIANTS.keys()), key="v3")
        per3 = st.selectbox("Período ", pers, key="p3")
        V = in_period(C[C.variante == v3], per3).sort_values("señal", ascending=False).head(1000).copy()
        for col in ("señal", "entrada", "salida"):
            V[col] = V[col].map(fmt_date)
        V["zona"] = V["zona"].map(lambda z: ZN[z])
        show_df(V[["ticker", "sector", "zona", "señal", "entrada", "salida", "px_ent", "px_sal", "ret", "velas", "motivo"]]
                .rename(columns={"px_ent": "Px ent.", "px_sal": "Px sal.", "ret": "Ret %"}), hide_index=True, height=520)
        st.caption("Se muestran las 1000 más recientes.")

    with tab5:
        v5 = st.selectbox("Variante  ", list(VARIANTS.keys()), key="v5")
        per5 = st.selectbox("Período  ", pers, key="p5")
        k5 = st.number_input("Cuántas mostrar", 10, 200, 30, 10)
        W = in_period(C[C.variante == v5], per5).nsmallest(int(k5), "ret").copy()
        for col in ("señal", "entrada", "salida"):
            W[col] = W[col].map(fmt_date)
        W["zona"] = W["zona"].map(lambda z: ZN[z])
        show_df(W[["ticker", "sector", "zona", "señal", "entrada", "salida", "px_ent", "px_sal", "ret", "gap_ent", "gap_sal",
                   "nivel_stop", "hist_pos", "velas", "motivo"]].rename(columns={"hist_pos": "Hist MACD ≥0 alguna vez", "px_ent": "Px ent.", "px_sal": "Px sal.", "ret": "Ret %",
                   "gap_ent": "Gap entrada %", "gap_sal": "Gap/caída última vela %", "nivel_stop": "Nivel stop"}),
                hide_index=True, height=560)
        st.caption("Cómo leerla: «Gap/caída última vela» ≈ −90% en una sola vela suele ser un dato malo (split sin ajustar, ticker "
                   "con cambio de símbolo) o un colapso real (quiebra, fraude). Si se repite el mismo ticker en varias variantes, "
                   "revisalo en TradingView. Si el Px sal. está muy por debajo del Nivel stop, fue hueco: ningún stop lo evita.")

    with tab6:
        st.markdown("Cartera simulada con la estrategia **sin stop (S0)**: cuánto se arriesga en cada operación y cuánto drawdown tendría el conjunto, "
                    "no el promedio por operación.")
        with st.expander("Parámetros (valores por defecto recomendados)"):
            cap = st.number_input("Capital inicial (USD)", 1000, 10000000, 100000, 1000)
            rk = st.number_input("Riesgo por operación (% del capital)", 0.1, 5.0, 0.5, 0.1)
            mp = st.number_input("Máximo de posiciones simultáneas", 5, 100, 40, 1)
            mw = st.number_input("Tope por posición (% del capital)", 2.0, 50.0, 10.0, 1.0)
        S0c = C[(C.variante == list(VARIANTS)[0]) & C.path.notna()]
        # Inicio de la simulación: primer año con al menos MIN_TICK acciones distintas operando (antes hay pocas
        # sobrevivientes y la curva no representa una cartera diversificada)
        MIN_TICK = 100
        yr = S0c.groupby(S0c["entrada"].dt.year)["ticker"].nunique()
        ok_years = yr[yr >= MIN_TICK]
        y0 = int(ok_years.index[0]) if len(ok_years) else int(yr.index[0]) if len(yr) else 1900
        S0c = S0c[S0c["entrada"] >= pd.Timestamp(f"{y0}-01-01")]
        rows, curves = [], {}
        spy = ss.bench.get("SPY")
        for per in pers:
            P = in_period(S0c, per)
            if len(P) < 50:
                continue
            sims = {}
            for name, mode in (("Riesgo fijo (3×ATR)", "riesgo"), ("Peso igual", "igual")):
                eq, info = portfolio_sim(P, cap, rk, int(mp), mw, 0.1 if comm else 0.0, mode)
                sims[name] = (eq, info)
            lo = max(e.index[0] for e, _ in sims.values())
            end_p = PERIODS[per][1]
            hi = min(pd.Timestamp(end_p), max(e.index[-1] for e, _ in sims.values())) if end_p else max(e.index[-1] for e, _ in sims.values())
            sp = None
            if spy is not None:
                sp = spy.reindex(pd.date_range(lo, hi, freq="7D"), method="ffill").dropna()
                if len(sp) > 10:
                    lo = max(lo, sp.index[0])
                else:
                    sp = None
            for name, (eq, info) in sims.items():
                e2 = eq[(eq.index >= lo) & (eq.index <= hi)]
                e2 = e2 / e2.iloc[0] * cap
                rows.append({"Período": per, "Cartera": name, **equity_stats(e2), **info})
                curves[(per, name)] = e2
            if sp is not None:
                sp = sp[(sp.index >= lo) & (sp.index <= hi)]
                s2 = sp / sp.iloc[0] * cap
                rows.append({"Período": per, "Cartera": "SPY comprar y mantener", **equity_stats(s2)})
                curves[(per, "SPY")] = s2
        if rows:
            show_df(pd.DataFrame(rows), hide_index=True, column_config={c_: st.column_config.NumberColumn(format="%.2f") for c_ in
                    ["Retorno total %", "Retorno anual %", "Drawdown máx. %", "Calmar", "Volat. anual %", "Retorno/Volat.", "Años", "posiciones medias"]})
            for per in pers:
                cs = {n: curves[(p_, n)] for (p_, n) in curves if p_ == per}
                if cs:
                    st.caption(f"Curva de capital (escala logarítmica) · {per}")
                    df_c = pd.DataFrame(cs)
                    try:
                        import altair as alt
                        lg = df_c.reset_index().melt("index", var_name="Cartera", value_name="Capital")
                        st.altair_chart(alt.Chart(lg).mark_line().encode(
                            x=alt.X("index:T", title=None), y=alt.Y("Capital:Q", scale=alt.Scale(type="log"), title="Capital (log)"),
                            color="Cartera:N"), use_container_width=True)
                    except Exception:
                        st.line_chart(np.log10(df_c))
            st.caption(f"Ventana común: la simulación arranca en {y0} (primer año con ≥{MIN_TICK} acciones operando) y SPY se compara en el mismo tramo. "
                       "Cada período se corta en su fecha final (las posiciones abiertas se valúan a mercado), para no regalar semanas en efectivo. Orden de prioridad fijo: con más señales que lugares libres entran primero las de menor ATR/precio. "
                       "Las pérdidas por huecos (−40 a −55% en una vela) no se evitan con ningún stop semanal: el tamaño por riesgo "
                       "limita el daño a que sean posiciones chicas, pero el cálculo asume que se pierde la distancia 3×ATR, y un hueco puede pasarla. "
                       "Sesgo de supervivencia: tickers de hoy. Informativo, no es recomendación de inversión.")
        else:
            st.info("Faltan operaciones S0 cerradas en estos períodos. Escaneá más lotes.")

    with tab4:
        st.markdown("""
- **Base:** entrada SS (HA verde + MACD y RSI subiendo), salida por cruce bajista del MACD (DEMA 12/26/9). Long only. Órdenes al cierre, ejecución en la apertura siguiente.
- **Stops:** S1 = entrada − 3×ATR(14) en la señal, fijo. S2 = igual pero sube con el precio (cierre − 3×ATR). S3 = mínimo de las últimas 10 velas, sube pero nunca baja. S4 = −15% fijo.
  Se activan **dentro de la vela** si el mínimo toca el nivel; si la vela abre por debajo, se sale a la apertura (hueco). Si coinciden stop y salida por señal, manda lo que ocurra primero.
- **Períodos (por fecha de la señal):** Diseño ≤ 2017 · Validación 2018–2023 · Reservado ≥ 2024. El criterio para elegir un stop se define con Diseño y se confirma en Validación. El Reservado se mira **una sola vez**.
- **Ret. medio sin 1% extremos:** media quitando el 1% mejor y el 1% peor, para ver cuánto del promedio depende de casos raros.
- **Prueba múltiple:** con solo 4 stops + sin stop la penalización es chica, pero ajustar los parámetros (3×, 10 velas, 15%) a mano después de ver resultados la haría grande. Por eso están fijos.
- **Límites:** sesgo de supervivencia (tickers de hoy), operaciones correlacionadas entre acciones, sin límite de capital ni tamaño de posición, comisión opcional. En semanal el mínimo de la vela puede tocar el stop un día cualquiera de la semana.
- Fuente yfinance. Informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
