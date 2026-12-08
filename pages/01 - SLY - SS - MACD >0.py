"""
SLY | MACD CROSS SCANNER  (Streamlit)

Busca cruces del MACD (linea MACD cruzando su señal) en 4 horas, diario, semanal y mensual,
que ocurran con el MACD por encima de un umbral (por defecto: sobre 0 o mayor a -10).

Base de datos y estructura: tu SLY SIGNAL MONITOR V56 (mismos tickers, sectores, lotes y session_state).
Motor MACD: el de tu SLY MACD Momentum Alpha PRO (DEMA 12/26 y señal EMA 9).
Informacion educativa, no es recomendacion de inversion.
"""
import time
import zlib

import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:  # sin yfinance solo funciona el modo demo
    yf = None

# ─────────────────────────────────────────────
# MAPEO SECTORIAL Y TICKERS (los de tu monitor V56)
# ─────────────────────────────────────────────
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


def get_sector(ticker):
    for sector, members in SECTOR_MAP.items():
        if ticker.upper() in members:
            return sector
    return "OTROS / SMALL CAPS"


RAW_TICKERS = "BIL, SPY, QQQ, ARKK, BOTZ, DBC, GLD, BND, VWO, VNQ, HYG, VEA, EMB, AAPL, AMZN, TSLA, MSFT, META, NVDA, GOOGL, ARGT, MELI, GLOB, TTWO, RKLB, HOOD, HOG, MSTR, COIN, SWK, INTC, AMD, DIS, GME, ABNB, AMC, KO, DIA, F, ADBE, MO, C, COST, DE, DOCU, GE, ETSY, HAL, CRM, HSBC, IBM, JD, JNJ, LMT, MA, MCD, NFLX, NKE, PYPL, PEP, PBR, SHOP, SNAP, SONY, SPOT, SBUX, TGT, UL, WMT, SMCI, JPM, WFC, AVGO, MU, LLY, UNH, V, QCOM, HD, BAC, GGAL, BABA, YPF, PAM, XOM, AMAT, GS, ACN, MARA, SNOW, ORCL, UBER, DELL, LRCX, CVX, CSCO, CRWD, CVNA, BA, VRT, HUBS, MRK, PLTR, NEE, CAT, PFE, LIN, CMG, GM, BKNG, PG, MRVL, LOW, TXN, ADI, MS, DAL, AMGN, T, LCID, ABBV, NOW, UPS, LEN, BMY, ENPH, SOUN, INTU, SPGI, CMCSA, DHR, AXP, DHI, RTX, BK, CME, PANW, KLAC, BLK, ICE, MDLZ, MRNA, VOO, VTI, VUG, VTV, IWF, IJH, IJR, VIG, VGT, XLK, VO, IWM, TLT, VB, SCHX, XLF, XLV, SCHF, MUB, XLE, XLI, XLY, VHT, SOXX, PHO, XLRE, SCHH, IYR, ICF, DUOL, LUV, AFRM, ITA, SH, IEF, VGIT, GOVT, SGOV, IBIT, EETH, SATL, RMAX, COMP, AGNT, OPAD, OPEN, SSO, SCHD, EWJ, EWZ, EWW, ECH, INDA, EWT, EWS, ENZL, EWA, DGRO, PINS, ZM, ULTA, PM, SCHW, MMM, FDX, CVS, PSX, DASH, KMB, MSI, MNST, TMO, EA, TMUS, ABT, BX, VZ, ISRG, DDOG, MCHI, BSV, IFS, BAP, BVN, TQQQ, SOXL, TMF, SPXL, UPRO, TECL, YINN, SQQQ, FAS, TNA, LABU, SPXS, SOXS, MCO, CL, MAR, KDP, UNP, TEAM, GEHC, SOFI, CCL, NET, WST, MKC, GDDY, HPE, MDB, WBD, KHC, EBAY, HLT, FISV, EEM, AAL, JMIA, BP, BB, BBD, SVXY, REK, VIST, ADM, TSM, RIOT, TLRY, NOC, CGC, GD, IIPR, SYM, NU, ANET, OXY, O, ASML, VEGI, OKLO, PFF, RDDT, SPYD, HSY, PTON, DJT, BITX, KODK, VIXY, RACE, LULU, HMC, FWONK, TS, TX, HIMS, ITUB, ABEV, BIDU, GRWG, HYFM, MANU, FAZ, FNGU, MSFU, AAPU, FBL, LOMA, DLTR, DUK, GPRK, NEM, SO, QBTS, RGTI, BITI, PCAR, NVO, UMAC, AXON, XYZ, PDD, NTES, SOS, RCAT, BN, VALE, ARM, QSI, TM, WM, URTH, BBAR, IRS, BIOX, EDN, SUPV, XP, BBAI, DAPP, TEM, KULR, INBS, TBX, EAT, LMND, UUUU, GDX, ASTS, RCL, APP, PAGS, TTT, UNCY, PL, NIO, CONY, CLOV, JOBY, UGL, TBF, BYND, TWLO, MMSI, LODE, TBT, CEG, UUP, OTLY, SHY, IEI, TLH, IREN, NWTG, FLIN, OSCR, ALAB, AMZY, APLY, AVY, BG, BIIB, BMA, CELH, CEPU, CRESY, DOW, DPZ, EWY, FXI, FXY, HON, HUT, IGPT, LAES, ONON, PYPY, SEDG, SLB, SNA, STLA, STZ, TTEK, URBN, VSCO, AAP, YBIT, ADP, HERO, ABSI, PDBA, MAGS, B, SMMT, SETH, SLV, PATH, AIQ, SHEL, TGS, PSQ, MKL, XLP, XPEV, DXYZ, MSTY, CRCL, PLBY, FIG, AOM, OWNB, BKR, SPYG, USO, APLD, ASPN, AUR, BITO, BKCH, BLDR, BLOK, CDNS, COO, DAVA, EIX, EL, ELF, EVTL, FEZ, FSLR, GAUZ, GPN, HDV, HELO, BMRN, VXUS, URA, ACWI, NVDL, GRAB, GTLB, VT, SPMO, QQQM, IONQ, TSLL, AMZU, SBET, JEPQ, JEPI, QYLD, TXRH, ABCL, AOK, VBR, IAU, IEO, ZETA, KBH, OMC, RYDE, SVCO, POOL, VYM, ANF, TMDX, MTUM, BMNR, TMQ, BNKK, VEEE, QNRX, HRZN"

TICKERS = sorted(list(set([t.strip() for t in RAW_TICKERS.split(",") if t.strip()])))

# ─────────────────────────────────────────────
# TEMPORALIDADES Y FUENTE DE DATOS
# ─────────────────────────────────────────────
TFS = {
    "1wk": {"label": "Semanal", "interval": "1wk", "period": "max"},
    "4h":  {"label": "4 horas", "interval": "1h",  "period": "730d"},   # Yahoo no ofrece 4h: se arma desde 1h
    "1d":  {"label": "Diario",  "interval": "1d",  "period": "max"},
    "1mo": {"label": "Mensual", "interval": "1mo", "period": "max"},
}
TF_ORDER = ["1wk", "4h", "1d", "1mo"]

CSS = """
<style>
    .stApp { background-color: #FFFFFF; color: #1C1E21; }
    .stDataFrame { font-size: 11px; font-family: 'Roboto Mono', monospace; }
    h1 { color: #004D40; font-weight: 800; border-bottom: 3px solid #004D40; }
    .stProgress > div > div > div > div { background-color: #004D40; }
    .sector-box { background-color: #F1F8E9; padding: 15px; border-radius: 8px; border-left: 5px solid #2E7D32; margin-bottom: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.05); }
    .sector-title { font-weight: bold; color: #1B5E20; font-size: 1.1em; }
</style>
"""


# ─────────────────────────────────────────────
# DESCARGA
# ─────────────────────────────────────────────
def _normalize(raw):
    if raw is None or len(raw) == 0:
        return pd.DataFrame()
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    need = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    if "Close" not in need:
        return pd.DataFrame()
    df = df[need].dropna(subset=["Close"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def synth(sym, tf):
    """Datos sinteticos para probar la app sin conexion. NO son precios reales."""
    seed = zlib.crc32((sym + tf).encode()) & 0xFFFFFFFF
    rng = np.random.default_rng(seed)
    n = {"4h": 2500, "1d": 3000, "1wk": 700, "1mo": 200}[tf]
    vol = {"4h": 0.012, "1d": 0.022, "1wk": 0.05, "1mo": 0.10}[tf]
    drift = 0.0004 if tf in ("4h", "1d") else 0.002
    base = float(rng.uniform(5, 400))
    r = rng.normal(drift, vol, n)
    close = base * np.exp(np.cumsum(r))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, vol / 5, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol / 3, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol / 3, n)))
    freq = {"4h": "4h", "1d": "B", "1wk": "W-MON", "1mo": "MS"}[tf]
    idx = pd.date_range(end=pd.Timestamp.now().normalize(), periods=n, freq=freq)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close,
                         "Volume": rng.uniform(1e5, 1e7, n)}, index=idx)


def fetch_ohlc(sym, tf, demo=False):
    """Devuelve (df, fuente). Lanza excepcion con un mensaje claro si no hay datos."""
    if demo:
        return synth(sym, tf), "SINTETICO (modo demo, no son precios reales)"
    if yf is None:
        raise RuntimeError("yfinance no esta instalado")
    cfg = TFS[tf]
    raw = yf.download(sym, interval=cfg["interval"], period=cfg["period"],
                      progress=False, auto_adjust=True, threads=False)
    df = _normalize(raw)
    if df.empty:
        raise RuntimeError("Yahoo no devolvio datos (ticker invalido o bloqueo/limite de pedidos)")
    src = f"Yahoo Finance (yfinance) | intervalo {cfg['interval']} | periodo {cfg['period']} | auto_adjust=True"
    if tf == "4h":
        off = "0min" if sym.upper().endswith("-USD") else "1h30min"   # cripto 24h; acciones desde 9:30
        agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
        if "Volume" in df.columns:
            agg["Volume"] = "sum"
        df = df.resample("4h", offset=off).agg(agg).dropna(subset=["Close"])
        src += " | velas de 4h armadas desde 1h"
    return df, src


# ─────────────────────────────────────────────
# MOTOR MACD (el de tu Pine / tu monitor V56)
# ─────────────────────────────────────────────
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def dema(s, n):
    e1 = ema(s, n)
    return 2 * e1 - ema(e1, n)


def macd_frame(df, fast, slow, sig, use_dema):
    c = df["Close"].astype(float)
    ma = dema if use_dema else ema
    macd = ma(c, fast) - ma(c, slow)
    signal = ema(macd, sig)
    return pd.DataFrame({"close": c, "macd": macd, "signal": signal, "hist": macd - signal})


def last_bar_is_open(df, tf, now=None):
    """True si la ultima vela todavia no cerro (se usa para ignorarla)."""
    ts = df.index[-1]
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    tz = getattr(df.index, "tz", None)
    now = now.tz_convert(tz) if tz is not None else now.tz_localize(None)
    if tf == "1d":
        return ts.normalize() >= now.normalize()
    if tf == "1wk":
        return now < ts + pd.Timedelta(days=7)
    if tf == "1mo":
        return now < ts + pd.DateOffset(months=1)
    if tf == "4h":
        return now < ts + pd.Timedelta(hours=4)
    return False


def regime_array(close, p):
    """+1 = EMA rapida > EMA lenta (alcista), -1 = bajista, 0 = sin dato (menos velas que la EMA lenta)."""
    c = pd.Series(np.asarray(close, dtype=float))
    ef, es = ema(c, p["ema_fast"]).to_numpy(), ema(c, p["ema_slow"]).to_numpy()
    reg = np.where(ef > es, 1, np.where(ef < es, -1, 0))
    reg[: p["ema_slow"] - 1] = 0
    return reg


def find_crosses(mf, p):
    """Todos los cruces MACD/señal. 'valido' = el MACD estaba sobre el umbral en el cruce."""
    macd = mf["macd"].to_numpy()
    sig = mf["signal"].to_numpy()
    close = mf["close"].to_numpy()
    n = len(mf)
    prev_m = np.r_[np.nan, macd[:-1]]
    prev_s = np.r_[np.nan, sig[:-1]]
    warm = np.arange(n) >= p["warmup"]
    up = (macd > sig) & (prev_m <= prev_s) & warm
    dn = (macd < sig) & (prev_m >= prev_s) & warm
    pct = macd / close * 100
    ok = (macd >= p["thr_abs"]) if p["thr_mode"] == "abs" else (pct >= p["thr_pct"])
    reg = regime_array(close, p)
    if p.get("use_ema_filter"):
        ok = ok & (((reg == 1) & up) | ((reg == -1) & dn))
    pos = np.where(up | dn)[0]
    return pd.DataFrame({
        "fecha": mf.index[pos],
        "tipo": np.where(up[pos], "alcista", "bajista"),
        "macd": macd[pos],
        "macd_pct": pct[pos],
        "valido": ok[pos],
        "regimen": np.where(reg[pos] == 1, "alcista", np.where(reg[pos] == -1, "bajista", "sin dato")),
        "pos": pos,
    })


def scan_tf(df, tf, p):
    """Resultado del escaneo de un activo en una temporalidad."""
    if df is None or len(df) < p["warmup"] + 5:
        return None
    d = df
    dropped = False
    if p["closed_only"] and last_bar_is_open(d, tf):
        d = d.iloc[:-1]
        dropped = True
    if len(d) < p["warmup"] + 5:
        return None
    mf = macd_frame(d, p["fast"], p["slow"], p["sig"], p["use_dema"])
    cr = find_crosses(mf, p)
    if p["cross_type"] == "Alcista":
        cr = cr[cr["tipo"] == "alcista"]
    elif p["cross_type"] == "Bajista":
        cr = cr[cr["tipo"] == "bajista"]
    cr = cr[cr["valido"]]
    n = len(mf)
    last = None
    if len(cr):
        r = cr.iloc[-1]
        last = {"fecha": r["fecha"], "tipo": r["tipo"], "macd": float(r["macd"]),
                "macd_pct": float(r["macd_pct"]), "bars_since": int(n - 1 - r["pos"])}
    rg = int(regime_array(mf["close"].to_numpy(), p)[-1])
    return {"n": n, "last": last, "regime": rg, "close": float(mf["close"].iloc[-1]),
            "macd_now": float(mf["macd"].iloc[-1]), "hist_now": float(mf["hist"].iloc[-1]),
            "dropped_open": dropped}


def regime_text(res):
    if res is None:
        return "n/d"
    return {1: "▲ Alcista", -1: "▼ Bajista", 0: "sin dato EMA"}[res["regime"]]


def cell_text(res, window, show_old):
    if res is None:
        return "n/d"
    L = res["last"]
    if L is None:
        return "—"
    b = L["bars_since"]
    if b > window and not show_old:
        return "—"
    arrow = "▲" if L["tipo"] == "alcista" else "▼"
    when = "ahora" if b == 0 else f"hace {b}v"
    old = " (antiguo)" if b > window else ""
    return f"{arrow} {when} · MACD {L['macd']:.2f}{old}"


def is_recent(res, window):
    return bool(res and res["last"] and res["last"]["bars_since"] <= window)


def build_matrix(raw, tf_sel, p, window, show_old):
    syms = sorted({s for tf in tf_sel for s in raw.get(tf, {})})
    rows = []
    for s in syms:
        row = {"Activo": s, "Sector": get_sector(s)}
        conf = 0
        recent = {}
        wk_sort = 10 ** 6
        for tf in tf_sel:
            item = raw.get(tf, {}).get(s)
            res = scan_tf(item["df"], tf, p) if item else None
            row[TFS[tf]["label"]] = cell_text(res, window, show_old)
            row["EMA " + TFS[tf]["label"]] = regime_text(res)
            rec = is_recent(res, window)
            recent[tf] = rec
            conf += int(rec)
            if tf == "1wk" and rec:
                wk_sort = res["last"]["bars_since"]
        price = None
        for tf in ("1d", "1wk", "4h", "1mo"):
            item = raw.get(tf, {}).get(s)
            if item is not None and len(item["df"]):
                price = float(item["df"]["Close"].iloc[-1])
                break
        row["Precio"] = round(price, 2) if price is not None else None
        row["Confluencia"] = conf
        row["_recent"] = recent
        row["_wk"] = wk_sort
        rows.append(row)
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────
# EVIDENCIA HISTORICA DE LOS CRUCES
# ─────────────────────────────────────────────
HORIZ = (5, 10, 20)


def history_stats(raw, tf, p):
    """Que paso despues de los cruces validos (todos los activos cargados en esa temporalidad)."""
    acc = {"up": [[] for _ in HORIZ], "dn": [[] for _ in HORIZ], "all": [[] for _ in HORIZ]}
    for s, item in raw.get(tf, {}).items():
        d = item["df"]
        if p["closed_only"] and len(d) and last_bar_is_open(d, tf):
            d = d.iloc[:-1]
        if len(d) < p["warmup"] + 30:
            continue
        mf = macd_frame(d, p["fast"], p["slow"], p["sig"], p["use_dema"])
        cr = find_crosses(mf, p)
        cr = cr[cr["valido"]]
        c = mf["close"]
        n = len(mf)
        warm = np.arange(n) >= p["warmup"]
        for k, h in enumerate(HORIZ):
            fwd = (c.shift(-h) / c - 1).to_numpy()
            acc["all"][k].append(fwd[warm & ~np.isnan(fwd)])
            for key, tipo in (("up", "alcista"), ("dn", "bajista")):
                pos = cr.loc[cr["tipo"] == tipo, "pos"].to_numpy()
                v = fwd[pos]
                acc[key][k].append(v[~np.isnan(v)])

    def cat(lst):
        return np.concatenate(lst) if lst else np.array([])

    rows = []
    spec = [("Cruce ALCISTA válido (% sube)", "up", False),
            ("Cruce BAJISTA válido (% baja)", "dn", True),
            ("TODAS las velas (% sube)", "all", False)]
    for name, key, down in spec:
        row = {"Situación": name}
        for k, h in enumerate(HORIZ):
            v = cat(acc[key][k])
            row[f"N {h}v"] = len(v)
            row[f"Acierto {h}v"] = (float((v < 0).mean() if down else (v > 0).mean()) * 100) if len(v) else np.nan
        v20 = cat(acc[key][2])
        row["Prom 20v"] = float(v20.mean() * 100) if len(v20) else np.nan
        row["Med 20v"] = float(np.median(v20) * 100) if len(v20) else np.nan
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
    if s.startswith("▲") and "(antiguo)" not in s:
        return "background-color: #C8E6C9; color: #1B5E20; font-weight: bold;"
    if s.startswith("▼") and "(antiguo)" not in s:
        return "background-color: #FFCDD2; color: #B71C1C; font-weight: bold;"
    if "(antiguo)" in s:
        return "background-color: #EEEEEE; color: #616161;"
    return ""


def style_map(styler, fn):
    return styler.map(fn) if hasattr(styler, "map") else styler.applymap(fn)


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
def main():
    st.set_page_config(layout="wide", page_title="SLY | MACD CROSS SCANNER")
    st.markdown(CSS, unsafe_allow_html=True)
    ss = st.session_state
    ss.setdefault("raw", {})
    ss.setdefault("errors", [])

    st.title("🛡️ SLY | MACD CROSS SCANNER")

    with st.sidebar:
        st.header("⚙️ Radar Ops")
        demo = st.checkbox("Modo demo (datos sintéticos, sin conexión)", value=False)
        tf_sel = st.multiselect("Temporalidades", TF_ORDER, default=TF_ORDER,
                                format_func=lambda k: TFS[k]["label"])
        batch_size = st.number_input("Activos por lote:", min_value=5, max_value=200, value=40)
        total_lotes = (len(TICKERS) // int(batch_size)) + 1
        batch_idx = st.selectbox("Lote:", list(range(total_lotes)), format_func=lambda x: f"Lote {x + 1}")
        pause = st.number_input("Pausa entre descargas (seg):", min_value=0.0, max_value=3.0, value=0.2, step=0.1)

        st.subheader("MACD")
        use_dema = st.checkbox("DEMA (zero-lag) como tu Pine", value=True)
        fast = st.number_input("Rápida", min_value=2, max_value=100, value=12)
        slow = st.number_input("Lenta", min_value=3, max_value=200, value=26)
        sig = st.number_input("Señal", min_value=2, max_value=50, value=9)

        st.subheader("Régimen EMA (descripción)")
        ema_fast = st.number_input("EMA rápida", min_value=2, max_value=500, value=52)
        ema_slow = st.number_input("EMA lenta", min_value=3, max_value=1000, value=260)
        use_ema_filter = st.checkbox("Además, exigir que el cruce sea a favor del régimen (▲ solo en alcista, ▼ solo en bajista)", value=False)

        st.subheader("Condición del cruce")
        cross_type = st.selectbox("Tipo de cruce", ["Alcista", "Bajista", "Ambos"], index=0)
        thr_mode = st.radio("El umbral se mide en", ["Unidades de precio", "% del precio"], index=0)
        thr_abs = st.number_input("MACD mínimo en el cruce (unidades)", value=-10.0, step=1.0)
        thr_pct = st.number_input("MACD mínimo en el cruce (% del precio)", value=-3.0, step=0.5)
        window = st.slider("Cruce 'reciente' = últimas N velas", min_value=0, max_value=10, value=2)
        show_old = st.checkbox("Mostrar también cruces antiguos", value=False)
        closed_only = st.checkbox("Solo velas cerradas (ignora la vela en curso)", value=True)

        go = st.button("🚀 ACTUALIZAR Y ACUMULAR", type="primary", use_container_width=True)
        clear = st.button("🗑️ Limpiar memoria")

    p = {"fast": int(fast), "slow": int(slow), "sig": int(sig), "use_dema": bool(use_dema),
         "thr_mode": "abs" if thr_mode == "Unidades de precio" else "pct",
         "thr_abs": float(thr_abs), "thr_pct": float(thr_pct), "cross_type": cross_type,
         "closed_only": bool(closed_only),
         "ema_fast": int(ema_fast), "ema_slow": max(int(ema_slow), int(ema_fast) + 1), "use_ema_filter": bool(use_ema_filter), "warmup": max(60, int(slow) * 2 + int(sig))}

    if clear:
        ss["raw"] = {}
        ss["errors"] = []
        st.rerun()

    if go:
        subset = TICKERS[int(batch_idx) * int(batch_size): (int(batch_idx) + 1) * int(batch_size)]
        ss["errors"] = []
        prog = st.progress(0)
        total = max(1, len(subset) * max(1, len(tf_sel)))
        done = 0
        for sym in subset:
            for tf in tf_sel:
                done += 1
                prog.progress(min(1.0, done / total), text=f"Auditando: {sym} · {TFS[tf]['label']}")
                try:
                    df, src = fetch_ohlc(sym, tf, demo=demo)
                    ss["raw"].setdefault(tf, {})[sym] = {
                        "df": df, "source": src,
                        "bajado": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")}
                except Exception as e:
                    ss["errors"].append((sym, TFS[tf]["label"], str(e)[:140]))
                if not demo and pause:
                    time.sleep(float(pause))
        st.rerun()

    raw = ss["raw"]
    if ss["errors"]:
        with st.expander(f"⚠️ {len(ss['errors'])} descargas fallidas (ver detalle)"):
            st.dataframe(pd.DataFrame(ss["errors"], columns=["Activo", "Temporalidad", "Motivo"]),
                         use_container_width=True)

    tab1, tab2, tab3 = st.tabs(["📋 Cruces", "🔍 Auditoría y evidencia", "ℹ️ De dónde sale la información"])

    # ───────── TAB 1: CRUCES ─────────
    with tab1:
        loaded = sum(len(v) for v in raw.values())
        if not loaded:
            st.info("Cargue lotes para iniciar (barra lateral → ACTUALIZAR Y ACUMULAR).")
        else:
            tf_show = [t for t in TF_ORDER if t in tf_sel and t in raw]
            df_m = build_matrix(raw, tf_show, p, int(window), bool(show_old))
            labels = [TFS[t]["label"] for t in tf_show]

            c1, c2 = st.columns(2)
            req = c1.multiselect("Exigir cruce reciente en:", tf_show,
                                 default=[t for t in ["1wk"] if t in tf_show],
                                 format_func=lambda k: TFS[k]["label"])
            min_conf = c2.slider("Confluencia mínima (temporalidades con cruce reciente)",
                                 min_value=0, max_value=max(1, len(tf_show)), value=0)

            mask = pd.Series(True, index=df_m.index)
            for t in req:
                mask &= df_m["_recent"].apply(lambda d, t=t: bool(d.get(t, False)))
            mask &= df_m["Confluencia"] >= min_conf
            df_f = df_m[mask].sort_values(by=["Confluencia", "_wk", "Activo"], ascending=[False, True, True])

            st.subheader("📊 RESUMEN POR SECTOR (con los filtros actuales)")
            if len(df_f):
                summary = df_f.groupby("Sector")["Activo"].apply(list).reset_index()
                cols = st.columns(3)
                for idx, row in summary.iterrows():
                    with cols[idx % 3]:
                        st.markdown(
                            f"<div class='sector-box'><div class='sector-title'>{row['Sector']}: {len(row['Activo'])}</div>"
                            f"<div style='font-size: 0.85em;'>{', '.join(row['Activo'])}</div></div>",
                            unsafe_allow_html=True)
            else:
                st.info("Ningún activo cumple los filtros actuales.")

            st.subheader(f"📋 Matriz de cruces ({len(df_f)} de {len(df_m)} activos cargados)")
            cols_show = ["Activo", "Sector"] + labels + ["EMA " + l for l in labels] + ["Confluencia", "Precio"]
            st.dataframe(style_map(df_f[cols_show].style, color_cells), use_container_width=True, height=600)
            st.download_button("⬇️ Descargar CSV", df_f[cols_show].to_csv(index=False).encode("utf-8"),
                               file_name="sly_macd_cross.csv", mime="text/csv")
            st.caption("▲ cruce alcista · ▼ cruce bajista · «hace Nv» = N velas atrás · MACD = valor de la línea MACD en el cruce. "
                       "Verde/rojo = reciente; gris = antiguo. Columnas «EMA …» = régimen actual de cada temporalidad: ▲ si la EMA rápida está sobre la lenta, ▼ si está debajo; «sin dato EMA» si hay menos velas que la EMA lenta.")

    # ───────── TAB 2: AUDITORIA ─────────
    with tab2:
        if not any(raw.values()):
            st.info("Cargue lotes para auditar.")
        else:
            syms = sorted({s for v in raw.values() for s in v})
            a1, a2 = st.columns(2)
            sym = a1.selectbox("Activo", syms)
            tfs_av = [t for t in TF_ORDER if t in raw and sym in raw[t]]
            tf = a2.selectbox("Temporalidad", tfs_av, format_func=lambda k: TFS[k]["label"])
            item = raw[tf][sym]
            d = item["df"]
            st.markdown(f"**Fuente:** {item['source']}  \n**Descargado:** {item['bajado']}  \n"
                        f"**Velas:** {len(d)} · **Desde:** {d.index[0]} · **Hasta:** {d.index[-1]}")
            if p["closed_only"] and len(d) and last_bar_is_open(d, tf):
                st.caption("La última vela está en curso y se ignora (opción «Solo velas cerradas»).")
                d = d.iloc[:-1]
            if len(d) < p["warmup"] + 5:
                st.warning("Pocas velas para calcular el MACD de forma confiable.")
            else:
                mf = macd_frame(d, p["fast"], p["slow"], p["sig"], p["use_dema"])
                cr = find_crosses(mf, p)
                c = mf["close"]
                for h in HORIZ:
                    fwd = (c.shift(-h) / c - 1) * 100
                    cr[f"Ret {h}v %"] = fwd.to_numpy()[cr["pos"].to_numpy()]
                cr = cr.drop(columns=["pos"]).iloc[::-1].head(40)
                cr = cr.rename(columns={"fecha": "Fecha", "tipo": "Tipo", "macd": "MACD", "macd_pct": "MACD % precio", "valido": "Válido", "regimen": "Régimen EMA"})
                st.markdown("**Últimos cruces (los más recientes primero)** — «Válido» = MACD sobre el umbral en el cruce.")
                st.dataframe(cr.round(3), use_container_width=True)
                st.download_button("⬇️ CSV de cruces", cr.to_csv(index=False).encode("utf-8"),
                                   file_name=f"cruces_{sym}_{tf}.csv", mime="text/csv")
                st.markdown("**Últimas 15 velas con el cálculo**")
                tail = mf.tail(15).copy()
                st.dataframe(tail.round(4), use_container_width=True)

            st.divider()
            tf_h = st.selectbox("Evidencia histórica en", [t for t in TF_ORDER if t in raw],
                                format_func=lambda k: TFS[k]["label"], key="tf_hist")
            st.markdown(f"**¿Qué pasó después de los cruces válidos?** (todos los activos cargados en {TFS[tf_h]['label']}: "
                        f"{len(raw[tf_h])} activos)")
            hs = history_stats(raw, tf_h, p)

            def _paint(df):
                out = pd.DataFrame("", index=df.index, columns=df.columns)
                base = df.iloc[2]
                for i in (0, 1):
                    for h in HORIZ:
                        col = f"Acierto {h}v"
                        ref = base[col] if i == 0 else 100 - base[col]
                        v = df.at[i, col]
                        if pd.notna(v) and pd.notna(ref):
                            if v >= ref + 5:
                                out.at[i, col] = "background-color: #C8E6C9;"
                            elif v <= ref - 5:
                                out.at[i, col] = "background-color: #FFCDD2;"
                return out

            st.dataframe(hs.style.apply(_paint, axis=None).format(
                {c: "{:.1f}" for c in hs.columns if c.startswith(("Acierto", "Prom", "Med"))}),
                use_container_width=True)
            st.caption("Verde/rojo = 5 puntos o más mejor/peor que la referencia (para ▼ la referencia es 100 − % sube). "
                       "Las velas seguidas se solapan: con N chico hay poca evidencia. El pasado no garantiza el futuro.")

    # ───────── TAB 3: FUENTES ─────────
    with tab3:
        st.markdown("""
### De dónde sale cada dato

**Precios (OHLC):** Yahoo Finance, descargados con `yfinance` en el momento de apretar *Actualizar y acumular*.
- Semanal → intervalo `1wk`, diario → `1d`, mensual → `1mo`, todos con `period="max"` y `auto_adjust=True`
  (precios ajustados por splits y dividendos).
- **4 horas:** Yahoo no ofrece 4h. Se descargan velas de `1h` (máximo ~730 días) y se agrupan de a 4 horas.
  Cripto (`-USD`) usa bloques de 00-04-08-12-16-20 UTC; acciones, bloques desde las 9:30 de la bolsa.
- Cada descarga queda guardada con su fuente y su hora (pestaña *Auditoría*).

**Cálculo (el de tu Pine SLY MACD Momentum Alpha PRO):**
1. `DEMA(x, n) = 2·EMA(x, n) − EMA(EMA(x, n), n)`
2. `MACD = DEMA(cierre, 12) − DEMA(cierre, 26)` · `Señal = EMA(MACD, 9)` · `Histograma = MACD − Señal`
3. **Cruce alcista:** MACD pasa de ≤ señal a > señal en esa vela. **Cruce bajista:** al revés.
4. **Cruce válido:** el MACD en la vela del cruce es ≥ umbral (por defecto −10 en unidades de precio; al ser un número
   absoluto, pesa distinto en una acción de USD 5 que en una de USD 500: podés cambiarlo a «% del precio»).
5. **Régimen EMA (descripción):** EMA 52 vs EMA 260 sobre los cierres de cada temporalidad. Rápida sobre lenta = alcista; debajo = bajista.
   Si el activo tiene menos velas que la EMA lenta, se marca «sin dato EMA» (no se asume nada). Opcionalmente se puede exigir que el cruce sea a favor del régimen.
6. **Reciente:** el cruce ocurrió en las últimas N velas cerradas.

**Velas cerradas:** por defecto la vela en curso se ignora, porque un cruce a mitad de semana puede desaparecer al cierre.

**Límites:** Yahoo puede limitar pedidos o no devolver algunos tickers (se listan en «descargas fallidas»);
las primeras velas de cada serie no se usan hasta que el MACD se estabiliza; los datos de 4 horas de acciones son una
aproximación de las sesiones reales. Esto es información y no una recomendación de inversión.
""")


main()
