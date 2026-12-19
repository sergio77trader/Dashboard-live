# -*- coding: utf-8 -*-
"""
SLY · LABORATORIO DE PATRONES PREVIOS A GRANDES MOVIMIENTOS · cripto · diario

Pregunta: ¿hay algo medible en el gráfico (39 patrones) ANTES de que una cripto suba mucho o caiga mucho?

Definición de «grande» (sin trampas): el retorno de los próximos H días supera K veces la volatilidad HABITUAL del activo
(desvío de sus retornos diarios del último año × raíz de H). Así «grande» es comparable entre BTC y una cripto chica.
Cada patrón se mide solo con datos hasta el cierre del día de la señal; el movimiento se mide desde ese cierre.

Qué hace:
  1) Veredicto: para cada patrón y cada resultado (movimiento grande / suba grande / caída grande) compara la frecuencia con patrón
     contra la frecuencia normal («lift»). Intervalos y z por bootstrap de bloques de ~63 días (corrige superposición de ventanas y
     que las criptos se mueven juntas). Umbral de la «FUERTE» corregido por la cantidad de pruebas (Bonferroni).
  2) Antes del movimiento: promedio de indicadores en los 30 días previos a las señales que terminaron en suba grande / caída grande / nada.
  3) Modelo: regresión logística entrenada SOLO en Diseño y evaluada fuera de muestra (AUC y lift del 10% con mayor probabilidad).
  4) Escáner actual: qué criptos están hoy en estado «pre-movimiento».
Períodos: DISEÑO ≤ 2021 · VALIDACIÓN 2022–2023 · RESERVADO ≥ 2024 (oculto: UNA sola vez, solo con un patrón ya elegido).
Datos: Binance (endpoint público de datos de mercado) con respaldo KuCoin; Yahoo opcional. Se procesa por lotes y se acumulan candidatos.
Informativo, no es recomendación de inversión.
"""
import datetime as dt
import math
import warnings
import zlib
from statistics import NormalDist

import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:
    yf = None

st.set_page_config(page_title="SLY · Patrones previos a grandes movimientos", layout="wide")

# ============================== PARAMETROS ==============================
CRYPTO = ["BTC-USD", "ETH-USD", "BNB-USD", "XRP-USD", "ADA-USD", "SOL-USD", "DOGE-USD", "LTC-USD", "TRX-USD", "LINK-USD",
          "DOT-USD", "AVAX-USD", "XLM-USD", "BCH-USD", "ATOM-USD", "ETC-USD", "XMR-USD", "NEAR-USD", "UNI-USD", "ALGO-USD"]
PERIODS = {"Diseño (≤2021)": (None, "2021-12-31"), "Validación (2022–2023)": ("2022-01-01", "2023-12-31"),
           "Reservado (≥2024)": ("2024-01-01", None)}
DNAME, VNAME, RNAME = list(PERIODS.keys())
MIN_ROWS = 400          # filas mínimas por activo luego del calentamiento (~365 días)
BLOCK_DAYS = 63         # largo del bloque del bootstrap
MIN_DAYS, MIN_EVENTS = 150, 10
LIFT_MIN = 1.25
CONDS = {
    "SQZ": "Compresión: ancho de Bollinger en su 10% más bajo del año",
    "ATRL": "Compresión: ATR/precio en su 10% más bajo del año",
    "VRC": "Volatilidad de 10 días ≤ 0,5 × la de 60 días",
    "VDRY": "Volumen seco: promedio 10d ≤ 0,6 × promedio 100d",
    "VSPK": "Pico de volumen: hoy ≥ 2,5 × promedio de 20 días",
    "NHI": "Precio a menos de 5% del máximo de 90 días",
    "NLO": "Precio a menos de 5% del mínimo de 90 días",
    "STRU": "Estirada al alza: 20 días ≥ +2 desvíos",
    "STRD": "Estirada a la baja: 20 días ≤ −2 desvíos",
    "DEEP": "Caída profunda: 60% o más bajo su máximo de 365 días",
    "ABV": "Sobre su media de 200 días",
    "BLW": "Bajo su media de 200 días",
    "SQZ_VDRY": "Compresión + volumen seco",
    "SQZ_NHI": "Compresión + cerca del máximo de 90 días",
    "SQZ_NLO": "Compresión + cerca del mínimo de 90 días",
    "BRK_HI20": "Ruptura: cierra sobre el máximo de cierres de 20 días",
    "BRK_LO20": "Ruptura: cierra bajo el mínimo de cierres de 20 días",
    "BRK_HI55": "Ruptura: cierra sobre el máximo de cierres de 55 días",
    "BRK_LO55": "Ruptura: cierra bajo el mínimo de cierres de 55 días",
    "BIGGRN": "Día fuerte alcista: retorno de hoy ≥ +2 desvíos",
    "BIGRED": "Día fuerte bajista: retorno de hoy ≤ −2 desvíos",
    "STK_UP": "5 cierres seguidos al alza",
    "STK_DN": "5 cierres seguidos a la baja",
    "RSI_HI": "RSI(14) ≥ 75 (sobrecompra)",
    "RSI_LO": "RSI(14) ≤ 25 (sobreventa)",
    "MACD_UP": "Cruce MACD alcista en los últimos 3 días",
    "MACD_DN": "Cruce MACD bajista en los últimos 3 días",
    "EMA_UP": "Cruce alcista EMA20/EMA50 en los últimos 5 días",
    "EMA_DN": "Cruce bajista EMA20/EMA50 en los últimos 5 días",
    "EXT_UP": "Muy por encima de su media de 200 días (≥ 1,5×)",
    "EXT_DN": "Muy por debajo de su media de 200 días (≤ 0,7×)",
    "WIDE": "Vela de rango amplio: rango de hoy ≥ 2 × ATR previo",
    "NR7": "Vela de rango más angosto de los últimos 7 días",
    "NH365": "A menos de 2% del máximo de 365 días",
    "CRASH20": "Caída de 26% o más en 20 días",
    "PUMP20": "Suba de 42% o más en 20 días",
    "VEXP": "Volatilidad de 10 días ≥ 1,5 × la de 60 días (ya se expandió)",
    "VSPK_G": "Pico de volumen con vela verde (cierra sobre apertura)",
    "VSPK_R": "Pico de volumen con vela roja (cierra bajo apertura)",
}
CKEYS = list(CONDS.keys())
OUT = [("big", "Movimiento grande (suba o caída)"), ("up", "Suba grande"), ("dn", "Caída grande")]
N_TESTS = len(CKEYS) * len(OUT)
Z_CRIT = NormalDist().inv_cdf(1 - 0.05 / N_TESTS)
XC = ["bbw_p", "atrp_p", "lnvr", "lnvdry", "lnrvol", "lndhi", "lndlo", "r20z", "r60z", "dd365", "abv"]
XNAMES = {"bbw_p": "Ancho Bollinger (percentil)", "atrp_p": "ATR/precio (percentil)", "lnvr": "ln(vol 10d / vol 60d)",
          "lnvdry": "ln(volumen 10d / 100d)", "lnrvol": "ln(volumen relativo)", "lndhi": "ln(precio / máx. 90d)",
          "lndlo": "ln(precio / mín. 90d)", "r20z": "Retorno 20d en desvíos", "r60z": "Retorno 60d en desvíos",
          "dd365": "Caída desde máx. 365d", "abv": "Sobre SMA200"}


# ============================== DATOS ==============================
# Fuente preferida: Binance, endpoint público de «solo datos de mercado» (data-api.binance.vision: no necesita clave y,
# a diferencia de api.binance.com, normalmente no está bloqueado por región). Si no responde, KuCoin (también público).
# El volumen que se usa es el monto operado en USDT (mismo concepto que el volumen en USD de Yahoo).
try:
    import requests
except Exception:
    requests = None
import time

BINANCE_BASES = ["https://data-api.binance.vision", "https://api.binance.com", "https://api1.binance.com", "https://api-gcp.binance.com"]
KUCOIN_BASE = "https://api.kucoin.com"
START_MS = int(pd.Timestamp("2017-01-01").timestamp() * 1000)
SRC_CHOICES = ["Automática (Binance público → KuCoin)", "KuCoin", "Yahoo Finance"]
SRC_LABEL = {"binance": "Binance (datos públicos)", "kucoin": "KuCoin", "yahoo": "Yahoo Finance", "demo": "DEMO sintético", "none": "sin conexión"}
EXCLUDE = {"USDT", "USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "EUR", "EURI", "AEUR", "USDE", "USD1", "XUSD", "UST", "USTC",
           "WBTC", "WBETH", "BETH", "STETH", "PAXG", "XAUT", "GBP", "TRY", "BRL", "ARS", "RUB", "UAH", "BIDR", "IDRT", "BVND"}
# Respaldo si no se puede leer la lista en vivo (ordenada aprox. por tamaño). Puede incluir monedas ya deslistadas: las que no tengan datos se descartan solas.
STATIC_UNIVERSE = ["BTC", "ETH", "BNB", "XRP", "SOL", "ADA", "DOGE", "TRX", "AVAX", "LINK", "DOT", "LTC", "BCH", "XLM", "ATOM", "ETC", "NEAR", "UNI",
                   "ALGO", "FIL", "ICP", "HBAR", "VET", "AAVE", "MKR", "EOS", "XTZ", "SAND", "MANA", "AXS", "THETA", "EGLD", "ZEC", "DASH", "NEO",
                   "IOTA", "CHZ", "ENJ", "BAT", "ZIL", "CRV", "COMP", "SNX", "1INCH", "GRT", "RUNE", "KAVA", "QTUM", "ZRX", "YFI", "SUSHI", "LRC",
                   "KSM", "ANKR", "CELO", "ENS", "GALA", "APE", "IMX", "LDO", "OP", "ARB", "APT", "SUI", "SEI", "INJ", "TIA", "FET", "WLD", "PEPE",
                   "SHIB", "FLOKI", "BONK", "WIF", "JUP", "STX", "MINA", "FLOW", "ROSE", "AR", "CFX", "DYDX", "GMX", "PENDLE", "JASMY", "MASK",
                   "BLUR", "CKB", "TWT", "ONT", "RVN", "STORJ", "BAND", "KNC", "BAL", "UMA", "LUNC", "ICX", "WAVES", "ONE", "HOT", "SKL", "CELR",
                   "COTI", "OCEAN", "IOTX", "API3", "RLC", "SUPER", "ILV", "PYTH", "JTO", "STRK", "ENA", "ONDO", "TON", "RENDER", "TAO"]


def demo_ohlcv(seed, n=4200):
    """SINTÉTICO (solo para probar que la app corre): retornos con volatilidad que se agrupa, SIN ventaja direccional."""
    rng = np.random.default_rng(seed)
    om, a, b = 1.2e-5, 0.08, 0.90
    var_u = om / (1 - a - b)
    r = np.empty(n)
    h = var_u
    for i in range(n):
        r[i] = math.sqrt(h) * rng.standard_normal()
        h = om + a * r[i] ** 2 + b * h
    c = 100 * np.exp(np.cumsum(r))
    ix = pd.date_range(end=pd.Timestamp(dt.date.today()) - pd.Timedelta(days=1), periods=n, freq="D")
    s = np.sqrt(var_u)
    hi = c * np.exp(np.abs(r) * rng.uniform(0.2, 1.0, n) + 0.4 * s * rng.uniform(0, 1, n))
    lo = c * np.exp(-np.abs(r) * rng.uniform(0.2, 1.0, n) - 0.4 * s * rng.uniform(0, 1, n))
    vol = 1e6 * np.exp(rng.normal(0, 0.35, n)) * (0.5 + np.abs(r) / s)
    return pd.DataFrame({"Open": np.r_[c[0], c[:-1]], "High": hi, "Low": lo, "Close": c, "Volume": vol}, index=ix)


def _http_json(url, params=None, timeout=20, retries=3):
    if requests is None:
        raise RuntimeError("falta la librería requests")
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"HTTP {r.status_code}")
            if r.status_code in (418, 429):          # límite de pedidos: esperar y reintentar
                time.sleep(2 * (i + 1))
                continue
            break                                     # 451 (bloqueo regional), 404, etc.: no tiene sentido reintentar
        except Exception as e:
            last = e
            time.sleep(0.5 * (i + 1))
    raise last


@st.cache_data(ttl=900, show_spinner=False)
def detect_source(ver):
    """Devuelve (fuente, url base). Prueba Binance público y, si no responde, KuCoin."""
    for base in BINANCE_BASES:
        try:
            _http_json(base + "/api/v3/ping", timeout=6, retries=1)
            return "binance", base
        except Exception:
            continue
    try:
        _http_json(KUCOIN_BASE + "/api/v1/timestamp", timeout=6, retries=1)
        return "kucoin", KUCOIN_BASE
    except Exception:
        return "none", ""


def resolve_source(choice, demo):
    if demo:
        return "demo", ""
    if choice == SRC_CHOICES[2]:
        return "yahoo", ""
    if choice == SRC_CHOICES[1]:
        return "kucoin", KUCOIN_BASE
    src, base = detect_source(VERSION)
    return (src, base) if src != "none" else ("yahoo", "")


def binance_universe(base, top_n):
    """Pares spot contra USDT que hoy se operan en Binance, de mayor a menor volumen de 24 h (sin estables ni envueltas)."""
    info = _http_json(base + "/api/v3/exchangeInfo", {"permissions": "SPOT"}, timeout=40)
    ok = {s["baseAsset"] for s in info["symbols"] if s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"
          and s["baseAsset"] not in EXCLUDE}
    tick = _http_json(base + "/api/v3/ticker/24hr", timeout=40)
    vol = {t["symbol"]: float(t.get("quoteVolume") or 0) for t in tick}
    return sorted(ok, key=lambda b: -vol.get(b + "USDT", 0.0))[:top_n]


@st.cache_data(ttl=3600, show_spinner=False)
def get_universe(source, base, top_n, ver):
    if source == "binance":
        try:
            u = binance_universe(base, top_n)
            if len(u) >= 20:
                return u, "lista en vivo de Binance (spot USDT, por volumen)"
        except Exception:
            pass
    return STATIC_UNIVERSE[:top_n], "lista fija (no verificada en vivo contra Binance)"


def _frame(idx, o, h, l, c, v):
    df = pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=pd.DatetimeIndex(idx).normalize())
    df = df.astype(float)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df[(df["Close"] > 0) & (df["High"] > 0) & (df["Low"] > 0)]


def fetch_binance(base, sym, now_ms=None):
    now_ms = now_ms or int(time.time() * 1000)
    rows, end = [], None
    for _ in range(12):
        p = {"symbol": sym + "USDT", "interval": "1d", "limit": 1000}
        if end is not None:
            p["endTime"] = end
        d = _http_json(base + "/api/v3/klines", p)
        if not d:
            break
        rows = list(d) + rows
        if len(d) < 1000 or d[0][0] <= START_MS:
            break
        end = d[0][0] - 1
        time.sleep(0.03)
    rows = [r for r in rows if r[6] < now_ms]            # fuera la vela del día en curso (incompleta)
    if not rows:
        return None
    return _frame(pd.to_datetime([r[0] for r in rows], unit="ms"), [r[1] for r in rows], [r[2] for r in rows],
                  [r[3] for r in rows], [r[4] for r in rows], [r[7] for r in rows])          # volumen = monto en USDT


def fetch_kucoin(base, sym, now_s=None):
    now_s = now_s or int(time.time())
    rows, end = [], now_s
    for _ in range(12):
        start = max(START_MS // 1000, end - 1000 * 86400)
        d = _http_json(base + "/api/v1/market/candles", {"symbol": sym + "-USDT", "type": "1day", "startAt": start, "endAt": end})
        data = d.get("data") if isinstance(d, dict) else None
        if not data:
            break
        rows += data
        if start <= START_MS // 1000:
            break
        end = start - 1
        time.sleep(0.12)
    rows = [r for r in rows if int(r[0]) + 86400 <= now_s]   # fuera la vela del día en curso (incompleta)
    if not rows:
        return None
    # KuCoin: [inicio, apertura, CIERRE, máximo, mínimo, volumen, monto en USDT], de la más nueva a la más vieja
    return _frame(pd.to_datetime([int(r[0]) for r in rows], unit="s"), [r[1] for r in rows], [r[3] for r in rows],
                  [r[4] for r in rows], [r[2] for r in rows], [r[6] for r in rows])


def fetch_yahoo(sym):
    if yf is None:
        return None
    raw = yf.download(sym + "-USD", period="max", interval="1d", auto_adjust=True, progress=False)
    if raw is None or len(raw) == 0:
        return None
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    x = raw[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).astype(float)
    x.index = pd.DatetimeIndex(x.index).tz_localize(None).normalize()
    x = x[~x.index.duplicated(keep="last")]
    return x[x.index < pd.Timestamp.utcnow().tz_localize(None).normalize()]    # fuera el día en curso


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def fetch_one(sym, source, base, ver):
    """Descarga el historial diario de una cripto (None si no hay historia suficiente). Cacheado 6 h.
    Los errores de red NO se guardan en caché (la excepción sube): así un corte momentáneo no deja a la moneda afuera 6 horas."""
    if source == "demo":
        df = demo_ohlcv(zlib.crc32(sym.encode()))
    elif source == "binance":
        df = fetch_binance(base, sym)
    elif source == "kucoin":
        df = fetch_kucoin(base, sym)
    else:
        df = fetch_yahoo(sym)
    if df is None or len(df) < MIN_ROWS + 380:
        return None
    return df.astype("float32")


def get_coin(sym, source, base):
    try:
        return fetch_one(sym, source, base, VERSION)
    except Exception:
        return None


# ============================== INDICADORES (solo datos hasta el cierre de t) ==============================
def rank_pct(s, n):
    try:
        return s.rolling(n, min_periods=n).rank(pct=True)
    except Exception:
        return s.rolling(n, min_periods=n).apply(lambda x: (x <= x[-1]).mean(), raw=True)


def build_features(df, H, K):
    c, h, l = df["Close"].astype(float), df["High"].astype(float), df["Low"].astype(float)
    v = df["Volume"].astype(float).where(df["Volume"] > 0)
    lc = np.log(c)
    lr = lc.diff()
    sig60 = lr.rolling(60).std()
    sigL = lr.rolling(252).std()                       # volatilidad habitual del último año (define «grande»)
    ma20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    bbw = 4 * sd20 / ma20
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    atrp = atr / c
    o = df["Open"].astype(float)
    hh20, ll20 = c.shift(1).rolling(20).max(), c.shift(1).rolling(20).min()
    hh55, ll55 = c.shift(1).rolling(55).max(), c.shift(1).rolling(55).min()
    z1 = lr / sig60.shift(1)
    dd_ = c.diff()
    au = dd_.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    ad = (-dd_.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rsi = 100 - 100 / (1 + au / ad)
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    msg = macd.ewm(span=9, adjust=False).mean()
    cu = ((macd > msg) & (macd.shift(1) <= msg.shift(1))).astype(float)
    cd = ((macd < msg) & (macd.shift(1) >= msg.shift(1))).astype(float)
    e20, e50 = c.ewm(span=20, adjust=False).mean(), c.ewm(span=50, adjust=False).mean()
    xu = ((e20 > e50) & (e20.shift(1) <= e50.shift(1))).astype(float)
    xd = ((e20 < e50) & (e20.shift(1) >= e50.shift(1))).astype(float)
    sma200 = c.rolling(200).mean()
    rg = h - l
    r20 = lr.rolling(20).sum()
    extra = {
        "BRK_HI20": c > hh20, "BRK_LO20": c < ll20, "BRK_HI55": c > hh55, "BRK_LO55": c < ll55,
        "BIGGRN": z1 >= 2, "BIGRED": z1 <= -2,
        "STK_UP": (lr > 0).astype(float).rolling(5).sum() == 5, "STK_DN": (lr < 0).astype(float).rolling(5).sum() == 5,
        "RSI_HI": rsi >= 75, "RSI_LO": rsi <= 25,
        "MACD_UP": cu.rolling(3).max() == 1, "MACD_DN": cd.rolling(3).max() == 1,
        "EMA_UP": xu.rolling(5).max() == 1, "EMA_DN": xd.rolling(5).max() == 1,
        "EXT_UP": c >= 1.5 * sma200, "EXT_DN": c <= 0.7 * sma200,
        "WIDE": rg >= 2 * atr.shift(1), "NR7": rg <= rg.rolling(7).min(),
        "NH365": c >= 0.98 * c.rolling(365).max(),
        "CRASH20": r20 <= -0.30, "PUMP20": r20 >= 0.35,
    }
    vr = (lr.rolling(10).std() / sig60).replace([np.inf, -np.inf], np.nan)
    vdry = (v.rolling(10, min_periods=5).mean() / v.rolling(100, min_periods=50).mean()).replace([np.inf, -np.inf], np.nan)
    rvol = (v / v.rolling(20, min_periods=10).mean().shift(1)).replace([np.inf, -np.inf], np.nan)
    F = pd.DataFrame({
        "lc": lc, "sig60": sig60, "sigL": sigL,
        "bbw_p": rank_pct(bbw, 252), "atrp_p": rank_pct(atrp, 252),
        "vr": vr, "vdry": vdry, "rvol": rvol.clip(0, 8),
        "dhi": c / c.rolling(90).max(), "dlo": c / c.rolling(90).min(),
        "r20z": lr.rolling(20).sum() / (sig60 * math.sqrt(20)), "r60z": lr.rolling(60).sum() / (sig60 * math.sqrt(60)),
        "dd365": c / c.rolling(365).max() - 1, "abv": (c > c.rolling(200).mean()).astype(float),
    })
    core = ["sig60", "sigL", "bbw_p", "atrp_p", "vr", "vdry", "rvol", "dhi", "dlo", "r20z", "r60z", "dd365"]
    F = F.dropna(subset=core)
    F["lnvr"] = np.log(F["vr"].clip(lower=1e-3))
    F["lnvdry"] = np.log(F["vdry"].clip(lower=1e-3))
    F["lnrvol"] = np.log(F["rvol"].clip(lower=1e-3))
    F["lndhi"] = np.log(F["dhi"])
    F["lndlo"] = np.log(F["dlo"])
    F["r20z"] = F["r20z"].clip(-4, 4)
    F["r60z"] = F["r60z"].clip(-4, 4)
    sq = F["bbw_p"] <= 0.10
    F["SQZ"] = sq
    F["ATRL"] = F["atrp_p"] <= 0.10
    F["VRC"] = F["vr"] <= 0.5
    F["VDRY"] = F["vdry"] <= 0.6
    F["VSPK"] = F["rvol"] >= 2.5
    F["NHI"] = F["dhi"] >= 0.95
    F["NLO"] = F["dlo"] <= 1.05
    F["STRU"] = F["r20z"] >= 2
    F["STRD"] = F["r20z"] <= -2
    F["DEEP"] = F["dd365"] <= -0.6
    F["ABV"] = F["abv"] == 1
    F["BLW"] = F["abv"] == 0
    F["SQZ_VDRY"] = sq & F["VDRY"]
    F["SQZ_NHI"] = sq & F["NHI"]
    F["SQZ_NLO"] = sq & F["NLO"]
    for k_, s_ in extra.items():
        F[k_] = s_.reindex(F.index).fillna(False).astype(bool)
    F["VEXP"] = F["vr"] >= 1.5
    F["VSPK_G"] = F["VSPK"] & (c > o).reindex(F.index).fillna(False)
    F["VSPK_R"] = F["VSPK"] & (c < o).reindex(F.index).fillna(False)
    # resultado: desde el cierre de t hasta el cierre de t+H
    fr = (lc.shift(-H) - lc).reindex(F.index)
    ok = fr.notna()
    thr = K * F["sigL"] * math.sqrt(H)
    F["fr"] = fr
    F["up"] = (fr >= thr).astype(float).where(ok)
    F["dn"] = (fr <= -thr).astype(float).where(ok)
    F["big"] = np.maximum(F["up"], F["dn"])
    return F


def pool(data, H, K):
    parts = []
    for t, df in data.items():
        try:
            F = build_features(df, H, K)
        except Exception:
            continue
        if len(F) >= MIN_ROWS:
            F["asset"] = t
            parts.append(F)
    if len(parts) < 3:
        return None
    P = pd.concat(parts)
    P.index.name = "date"
    P = P.reset_index()
    fl = [c for c in P.columns if P[c].dtype == np.float64]
    P[fl] = P[fl].astype("float32")
    P["blk"] = ((P["date"] - pd.Timestamp("2010-01-01")).dt.days // BLOCK_DAYS).astype(int)
    return P


def pmask(P, rng_):
    lo, hi = rng_
    m = np.ones(len(P), bool)
    if lo:
        m &= (P["date"] >= pd.Timestamp(lo)).values
    if hi:
        m &= (P["date"] <= pd.Timestamp(hi)).values
    return m


# ============================== ESTADÍSTICA ==============================
def boot_lift(Nm, Km, N0, K0, B=400, seed=0):
    """Lift = (eventos/días con patrón) / (eventos/días totales). IC y z por bootstrap de bloques de tiempo."""
    nb = Nm.shape[0]
    rng = np.random.default_rng(seed)
    W = rng.multinomial(nb, np.full(nb, 1.0 / nb), size=B).astype(float)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pt = (Km.sum(0) / Nm.sum(0)) / (K0.sum() / N0.sum())
        lb = ((W @ Km) / (W @ Nm)) / ((W @ K0) / (W @ N0))[:, None]
        lb[~np.isfinite(lb)] = np.nan
        ll = np.log(lb)
        ll[~np.isfinite(ll)] = np.nan
        sd = np.nanstd(ll, axis=0)
        z = np.log(pt) / sd
        z[~np.isfinite(z)] = np.nan
        lo = np.nanpercentile(lb, 5, axis=0)
        hi = np.nanpercentile(lb, 95, axis=0)
    return pt, lo, hi, z


def cond_table(P, pname, rng_):
    m = pmask(P, rng_) & P["up"].notna().values
    S = P.loc[m]
    if len(S) < 300:
        return pd.DataFrame()
    b = pd.factorize(S["blk"])[0]
    Cm = S[CKEYS].values.astype(float)
    fr = S["fr"].values
    N0 = np.bincount(b).astype(float)
    Nm = np.stack([np.bincount(b, weights=Cm[:, j]) for j in range(len(CKEYS))], 1)
    Rm = np.stack([np.bincount(b, weights=Cm[:, j] * fr) for j in range(len(CKEYS))], 1)
    base_ret = fr.mean()
    rows = []
    for o, olab in OUT:
        y = S[o].values.astype(float)
        Km = np.stack([np.bincount(b, weights=Cm[:, j] * y) for j in range(len(CKEYS))], 1)
        K0 = np.bincount(b, weights=y)
        pt, lo, hi, z = boot_lift(Nm, Km, N0, K0, seed=zlib.crc32((pname + o).encode()) % 10000)
        base = K0.sum() / N0.sum()
        for j, k in enumerate(CKEYS):
            n, ke = Nm[:, j].sum(), Km[:, j].sum()
            rows.append({"Período": pname, "key": k, "Patrón": f"{k} · {CONDS[k]}", "out": o, "Resultado": olab,
                         "Días con patrón": int(n), "Eventos con patrón": int(ke),
                         "Tasa con patrón %": 100 * ke / n if n else np.nan, "Tasa base %": 100 * base,
                         "Lift": pt[j], "IC90 bajo": lo[j], "IC90 alto": hi[j], "z": z[j],
                         "Ret. medio H días % (con patrón)": 100 * np.expm1(Rm[:, j].sum() / n) if n else np.nan,
                         "Ret. medio H días % (base)": 100 * np.expm1(base_ret)})
    return pd.DataFrame(rows)


def verdict_table(tabs, unlock):
    d, v = tabs.get(DNAME), tabs.get(VNAME)
    if d is None or v is None or d.empty or v.empty:
        return pd.DataFrame()
    m = d.merge(v, on=["key", "out"], suffixes=("_d", "_v"))
    ok = (m["Días con patrón_d"] >= MIN_DAYS) & (m["Días con patrón_v"] >= MIN_DAYS) & \
         (m["Eventos con patrón_d"] >= MIN_EVENTS) & (m["Eventos con patrón_v"] >= MIN_EVENTS)
    up_both = (m["Lift_d"] >= LIFT_MIN) & (m["Lift_v"] >= LIFT_MIN)
    strong = ok & up_both & (m["z_d"] >= Z_CRIT) & (m["z_v"] >= Z_CRIT)
    cand = ok & up_both & (m["z_d"] >= 2) & (m["z_v"] >= 2)
    red = ok & (m["Lift_d"] <= 1 / LIFT_MIN) & (m["Lift_v"] <= 1 / LIFT_MIN) & (m["z_d"] <= -2) & (m["z_v"] <= -2)
    ver = np.where(~ok, "n insuficiente", np.where(strong, "FUERTE", np.where(cand, "CANDIDATO",
                                                                              np.where(red, "REDUCE (filtro)", "NO PASA"))))
    # ¿el patrón anticipa DIRECCIÓN o solo magnitud? Compara con el lado opuesto: si la caída grande también es más frecuente, es solo magnitud.
    look = {(k, o): (ld, lv) for k, o, ld, lv in zip(m["key"], m["out"], m["Lift_d"], m["Lift_v"])}
    od, ov, dirn = [], [], []
    for k, o, ld, lv in zip(m["key"], m["out"], m["Lift_d"], m["Lift_v"]):
        if o == "big":
            od.append(np.nan); ov.append(np.nan); dirn.append("—")
            continue
        a, b = look.get((k, "dn" if o == "up" else "up"), (np.nan, np.nan))
        od.append(a); ov.append(b)
        if np.isnan(a) or np.isnan(b):
            dirn.append("sin dato opuesto")
        else:
            dirn.append("SÍ" if (ld >= LIFT_MIN * a and lv >= LIFT_MIN * b) else "solo magnitud")
    res = pd.DataFrame({"Patrón": m["Patrón_d"], "Resultado": m["Resultado_d"],
                        "Lift Diseño": m["Lift_d"], "z Diseño": m["z_d"], "Lift Validación": m["Lift_v"], "z Validación": m["z_v"],
                        "Eventos Diseño": m["Eventos con patrón_d"], "Eventos Validación": m["Eventos con patrón_v"], "Veredicto": ver,
                        "Dirección": dirn, "Lift lado opuesto Diseño": od, "Lift lado opuesto Validación": ov})
    if unlock and tabs.get(RNAME) is not None and not tabs[RNAME].empty:
        r = tabs[RNAME][["key", "out", "Lift", "z"]].rename(columns={"Lift": "Lift Reservado", "z": "z Reservado"})
        mm = m[["key", "out"]].merge(r, on=["key", "out"], how="left")
        res["Lift Reservado"] = mm["Lift Reservado"].values
        res["z Reservado"] = mm["z Reservado"].values
    rank = {"FUERTE": 0, "CANDIDATO": 1, "REDUCE (filtro)": 2, "NO PASA": 3, "n insuficiente": 4}
    res["_o"] = res["Veredicto"].map(rank)
    res["_z"] = np.fmin(res["z Diseño"].fillna(-9), res["z Validación"].fillna(-9))
    return res.sort_values(["_o", "_z"], ascending=[True, False]).drop(columns=["_o", "_z"]).reset_index(drop=True)


# ============================== MODELO ==============================
def _sig(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def fit_logit(X, y, lam=5.0, it=50):
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-9] = 1.0
    Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    beta = np.zeros(Z.shape[1])
    R = lam * np.eye(Z.shape[1])
    R[0, 0] = 0.0
    for _ in range(it):
        p = _sig(Z @ beta)
        w = np.clip(p * (1 - p), 1e-6, None)
        g = Z.T @ (y - p) - R @ beta
        Hs = Z.T @ (Z * w[:, None]) + R
        step = np.linalg.solve(Hs, g)
        beta = beta + step
        if np.max(np.abs(step)) < 1e-7:
            break
    return mu, sd, beta


def pred_logit(m, X):
    mu, sd, beta = m
    return _sig(np.c_[np.ones(len(X)), (X - mu) / sd] @ beta)


def auc(y, s):
    y = y.astype(bool)
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(s).rank().values
    return (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def auc_boot(y, s, b, B=100, seed=0):
    nb = b.max() + 1
    idx = [np.where(b == i)[0] for i in range(nb)]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(B):
        ii = np.concatenate([idx[k] for k in rng.integers(0, nb, nb)])
        vals.append(auc(y[ii], s[ii]))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.nanpercentile(vals, [5, 95])


def train_models(P, H, end, okX):
    """Entrena con filas hasta `end` menos H+1 días (embargo: sus resultados miran H días hacia adelante)."""
    cut = pd.Timestamp(end) - pd.Timedelta(days=H + 1)
    m = (P["date"] <= cut).values & P["up"].notna().values & okX
    X = P.loc[m, XC].values
    models, base = {}, {}
    for o, _ in OUT:
        y = P.loc[m, o].values.astype(float)
        models[o] = fit_logit(X, y)
        base[o] = y.mean()
    return models, base


def model_table(P, H, models, okX):
    rows = []
    for pname, rng_ in PERIODS.items():
        m = pmask(P, rng_) & P["up"].notna().values & okX
        S = P.loc[m]
        if len(S) < 300:
            continue
        b = pd.factorize(S["blk"])[0]
        X = S[XC].values
        N0 = np.bincount(b).astype(float)
        for o, olab in OUT:
            y = S[o].values.astype(float)
            s = pred_logit(models[o], X)
            a = auc(y, s)
            insample = pname == DNAME
            alo, ahi = (np.nan, np.nan) if insample else auc_boot(y, s, b, B=100 if len(S) < 150000 else 30)
            top = (s >= np.quantile(s, 0.9)).astype(float)
            pt, lo, hi, z = boot_lift(np.bincount(b, weights=top)[:, None], np.bincount(b, weights=top * y)[:, None],
                                      N0, np.bincount(b, weights=y), seed=7)
            ok = (alo > 0.5) and (lo[0] > 1.0)
            rows.append({"Período": pname + (" (dentro de muestra)" if insample else " (fuera de muestra)"), "Resultado": olab,
                         "Filas": len(S), "Tasa base %": 100 * y.mean(), "AUC": a, "AUC IC90 bajo": alo, "AUC IC90 alto": ahi,
                         "Lift del 10% con mayor prob.": pt[0], "Lift IC90 bajo": lo[0], "Lift IC90 alto": hi[0],
                         "Capacidad": "—" if insample else ("DEMOSTRADA" if ok else "no demostrada")})
    return pd.DataFrame(rows)


def coef_table(models):
    rows = []
    for o, olab in OUT:
        beta = models[o][2][1:]
        for k, bv in zip(XC, beta):
            rows.append({"Resultado": olab, "Variable": XNAMES[k], "Coeficiente (estandarizado)": bv})
    return pd.DataFrame(rows)


# ============================== ANTES DEL MOVIMIENTO ==============================
def event_study(P, m, maxlag=30):
    g = P.groupby("asset")
    masks = {"Antes de SUBA grande": m & (P["up"] == 1).values, "Antes de CAÍDA grande": m & (P["dn"] == 1).values,
             "Sin movimiento grande": m & (P["big"] == 0).values}
    counts = {k: int(v.sum()) for k, v in masks.items()}
    series = {"Ancho de Bollinger (percentil anual)": P["bbw_p"], "Volatilidad 10d / 60d": P["vr"].clip(0, 3),
              "Volumen relativo (vs. promedio 20d)": P["rvol"], "Volumen 10d / 100d": P["vdry"].clip(0, 4)}
    rows = []
    for name, col in series.items():
        tmp = col.copy()
        tmp = pd.concat([P["asset"], tmp.rename("x")], axis=1)
        for k in range(0, maxlag + 1):
            sh = tmp.groupby("asset")["x"].shift(k) if k else tmp["x"]
            for gname, mk in masks.items():
                rows.append({"Indicador": name, "Días antes": -k, "Grupo": gname, "Promedio": float(np.nanmean(sh.values[mk]))})
    lc = P["lc"]
    for k in range(0, maxlag + 1):
        sh = (lc - g["lc"].shift(k)) / P["sig60"] if k else pd.Series(0.0, index=P.index)
        for gname, mk in masks.items():
            rows.append({"Indicador": "Retorno acumulado previo (en desvíos diarios)", "Días antes": -k, "Grupo": gname,
                         "Promedio": float(np.nanmean(sh.values[mk]))})
    return pd.DataFrame(rows), counts


# ============================== ESCÁNER ==============================
def scanner(P, models, base, okX):
    last = P.sort_values("date").groupby("asset").tail(1)
    last = last[last["date"] >= last["date"].max() - pd.Timedelta(days=5)]
    okl = np.isfinite(last[XC].values).all(1)
    last = last[okl]
    rows = []
    X = last[XC].values
    pr = {o: pred_logit(models[o], X) for o, _ in OUT}
    for i, (_, r) in enumerate(last.iterrows()):
        act = [k for k in CKEYS if k not in ("ABV", "BLW") and bool(r[k])]
        rows.append({"Cripto": r["asset"], "Fecha": r["date"].date(), "Patrones activos": ", ".join(act) if act else "—",
                     "Sobre SMA200": "Sí" if r["abv"] == 1 else "No",
                     "Prob. mov. grande %": 100 * pr["big"][i], "× la normal (grande)": pr["big"][i] / base["big"],
                     "Prob. suba grande %": 100 * pr["up"][i], "× la normal (suba)": pr["up"][i] / base["up"],
                     "Prob. caída grande %": 100 * pr["dn"][i], "× la normal (caída)": pr["dn"][i] / base["dn"]})
    return pd.DataFrame(rows).sort_values("× la normal (grande)", ascending=False).reset_index(drop=True)


# ============================== PATRÓN POR CRIPTO ==============================
def pattern_by_asset(P, key, H):
    """Para un patrón: en qué criptos apareció, qué pasó después y si hay una señal reciente (dentro de la ventana de H días)."""
    last_date = P["date"].max()
    rows = []
    for a, g in P.groupby("asset"):
        f = g[key].values.astype(bool)
        valid = g["up"].notna().values
        fv = f & valid
        nv = int(fv.sum())
        up = int(np.nansum(g["up"].values[fv]))
        dn = int(np.nansum(g["dn"].values[fv]))
        ls = g["date"].values[f][-1] if f.any() else None
        ds = int((last_date - pd.Timestamp(ls)).days) if ls is not None else None
        rows.append({"Cripto": a, "Días con señal": int(f.sum()), "Con resultado medido": nv,
                     "Subas grandes después": up, "% suba": 100 * up / nv if nv else np.nan,
                     "Caídas grandes después": dn, "% caída": 100 * dn / nv if nv else np.nan,
                     "Última señal": pd.Timestamp(ls).date() if ls is not None else None, "Días desde la última": ds,
                     "Señal reciente (dentro de H días)": "SÍ" if (ds is not None and ds <= H) else "no"})
    df = pd.DataFrame(rows)
    df["_s"] = (df["Señal reciente (dentro de H días)"] == "SÍ").astype(int)
    df["_d"] = df["Días desde la última"].fillna(10 ** 6)
    return df.sort_values(["_s", "_d"], ascending=[False, True]).drop(columns=["_s", "_d"]).reset_index(drop=True)


# ============================== REPLICACIÓN ENTRE LOTES ==============================
def replication_table(P, batches):
    """Cada lote de criptos es una muestra independiente (no se usó para elegir nada de otros lotes): ¿el lift se repite lote a lote?
    Solo Diseño + Validación. Un lote cuenta si tiene ≥30 días con el patrón y ≥3 eventos."""
    m = pmask(P, (None, PERIODS[VNAME][1])) & P["up"].notna().values
    S = P.loc[m]
    amap = {a: i for i, b in enumerate(batches) for a in b}
    bi = S["asset"].map(amap).fillna(-1).astype(int).values
    sel = bi >= 0
    S, bi = S[sel], bi[sel]
    nb = len(batches)
    if len(S) == 0 or nb == 0:
        return pd.DataFrame()
    C = S[CKEYS].values.astype(float)
    N0 = np.bincount(bi, minlength=nb).astype(float)
    rows = []
    for o, olab in OUT:
        y = S[o].values.astype(float)
        K0 = np.bincount(bi, weights=y, minlength=nb)
        for j, k in enumerate(CKEYS):
            n = np.bincount(bi, weights=C[:, j], minlength=nb)
            ke = np.bincount(bi, weights=C[:, j] * y, minlength=nb)
            with np.errstate(all="ignore"):
                lift = (ke / n) / (K0 / N0)
            ok = (n >= 30) & (ke >= 3) & (K0 > 0)
            rep = int((ok & (lift >= LIFT_MIN)).sum())
            rows.append({"key": k, "out": o, "Patrón": f"{k} · {CONDS[k]}", "Resultado": olab, "Lotes con datos": int(ok.sum()),
                         "Lotes con lift ≥ 1,25": rep, "Lotes con lift < 1": int((ok & (lift < 1)).sum()),
                         "Replica": ("SÍ" if ok.sum() >= 2 and rep / ok.sum() >= 0.6 else "no") if ok.sum() else "—"})
    return pd.DataFrame(rows)


def hist_entry(tabs, n_assets, n_batches, H, K):
    vt = verdict_table(tabs, False)
    short = {"big": "mov.", "up": "suba", "dn": "caída"}
    inv = {o[1]: o[0] for o in OUT}
    def names(v):
        if vt.empty:
            return "—"
        sel = vt[vt["Veredicto"] == v]
        return ", ".join(f"{p.split(' · ')[0]}→{short[inv[r]]}{'*' if d == 'SÍ' else ''}" for p, r, d in zip(sel["Patrón"], sel["Resultado"], sel["Dirección"])) or "—"
    return {"Lote": n_batches, "Criptos acumuladas": n_assets, "H": H, "K": K, "FUERTE": names("FUERTE"), "CANDIDATO": names("CANDIDATO")}


# ============================== CÁLCULO COMPLETO ==============================
VERSION = "v4-2026-12-19"     # cambiar al modificar compute()/datos: invalida resultados viejos guardados en caché


def compute(data, H, K, fails=(), batches=None, light=False):
    P = pool(data, H, K)
    if P is None:
        return {"error": "Menos de 3 criptos con datos suficientes."}
    okX = np.isfinite(P[XC].values).all(1)
    tabs = {pn: cond_table(P, pn, rg) for pn, rg in PERIODS.items()}
    base = {"error": None, "tabs": tabs, "assets": sorted(P["asset"].unique()), "fails": list(fails), "date_min": P["date"].min().date(),
            "date_max": P["date"].max().date(), "rows": len(P), "H": H, "K": K, "light": light}
    if light:
        return base
    mdl_d, _ = train_models(P, H, PERIODS[DNAME][1], okX)
    mt = model_table(P, H, mdl_d, okX)
    mdl_all, base_all = train_models(P, H, PERIODS[VNAME][1], okX)
    sc = scanner(P, mdl_all, base_all, okX)
    mk_es = pmask(P, (None, PERIODS[VNAME][1])) & P["up"].notna().values
    es, es_n = event_study(P, mk_es)
    rep = replication_table(P, batches or [base["assets"]])
    base.update({"model": mt, "coef": coef_table(mdl_d), "scan": sc, "es": es, "es_n": es_n, "rep": rep,
                 "P": P[["asset", "date", "up", "dn", "big"] + CKEYS]})
    return base


# ============================== UI ==============================
def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


def fmt(df, nd=2):
    d = df.copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):
            d[c] = d[c].round(nd)
    return d


def main():
    st.title("SLY · Patrones previos a grandes movimientos · criptos de Binance · por lotes")
    st.caption("¿Hay algo medible antes de una suba o caída grande? · diario · Diseño / Validación / Reservado · informativo, no es recomendación de inversión")
    ss = st.session_state
    for k, v in (("raw", {}), ("batches", []), ("fails", []), ("next", 0), ("R", None), ("hist", []), ("universe", []), ("uni_label", "")):
        ss.setdefault(k, v)
    with st.sidebar:
        H = st.selectbox("Horizonte del movimiento (días)", [10, 20, 40], index=1,
                         help="El movimiento se mide desde el cierre de la señal hasta H días después.")
        K = st.selectbox("«Grande» = más de … desvíos", [1.5, 2.0, 2.5], index=0,
                         help="Desvíos de la volatilidad habitual del último año, escalados a H días. 1,5 da más eventos (sobre todo de caída) y es el valor recomendado; "
                              "2,0 exige movimientos más extremos. Cada combinación de H y K que corras suma pruebas: anotala.")
        choice = st.selectbox("Fuente de datos", SRC_CHOICES, index=0,
                              help="Automática: prueba el endpoint público de datos de Binance y, si está bloqueado, usa KuCoin.")
        top_n = st.number_input("Cuántas criptos (las de más volumen en Binance)", min_value=30, max_value=200, value=120, step=10)
        lot_n = st.number_input("Tamaño del lote", min_value=10, max_value=50, value=25, step=5)
        demo = st.checkbox("Modo demo (datos SINTÉTICOS, solo para probar)", value=False)
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False, help="Solo UNA vez, con un patrón ya elegido en Diseño y Validación.")
        with st.expander("Lista propia (opcional)"):
            own = st.text_area("Una por línea, sin -USDT (ej. BTC). Si la completás, reemplaza a la lista automática.", "", height=160)
    source, base = resolve_source(choice, demo)
    own_list = [t.strip().upper().replace("-USDT", "").replace("-USD", "") for t in own.replace(",", "\n").split("\n") if t.strip()]
    if own_list:
        uni, ulabel = list(dict.fromkeys(own_list)), "lista propia"
    else:
        uni, ulabel = get_universe(source, base, int(top_n), VERSION)
    universe = ss.universe or uni
    st.write(f"Fuente: **{SRC_LABEL[source]}** · universo: **{len(universe)}** criptos ({ss.uni_label if ss.universe else ulabel})")
    if source == "yahoo" and choice == SRC_CHOICES[0] and not demo:
        st.warning("No pude conectar con Binance ni con KuCoin: uso Yahoo Finance (menos criptos y volumen agregado de varios mercados).")
    if source == "demo":
        st.warning("Datos SINTÉTICOS: los resultados no significan nada. Sirven solo para ver cómo se ve la app.")

    def begin():
        if not ss.universe:
            ss.universe, ss.uni_label = list(uni), ulabel

    def run_lot(lot, bar=None):
        loaded = []
        for i, s in enumerate(lot):
            df = get_coin(s, source, base)
            if df is None:
                ss.fails.append(s)
            else:
                ss.raw[s] = df
                loaded.append(s)
            if bar is not None:
                bar.progress((i + 1) / len(lot), text=f"Descargando {s} ({i + 1}/{len(lot)})")
        if loaded:
            ss.batches.append(loaded)

    def finish(light):
        R = compute(ss.raw, H, K, ss.fails, ss.batches, light=light)
        if not R.get("error"):
            ss.hist.append(hist_entry(R["tabs"], len(R["assets"]), len(ss.batches), H, K))
        return R

    c1, c2, c3, c4, c5 = st.columns(5)
    if c1.button("▶ Procesar próximo lote"):
        begin()
        lot = ss.universe[ss.next: ss.next + int(lot_n)]
        if lot:
            bar = st.progress(0.0, text="Descargando…")
            run_lot(lot, bar)
            ss.next += len(lot)
            bar.empty()
            with st.spinner("Calculando con todas las criptos acumuladas…"):
                ss.R = finish(False)
    if c2.button("⏩ Procesar todo lo que falta"):
        begin()
        bar = st.progress(0.0, text="Procesando lotes…")
        while ss.next < len(ss.universe):
            lot = ss.universe[ss.next: ss.next + int(lot_n)]
            run_lot(lot)
            ss.next += len(lot)
            bar.progress(min(ss.next / len(ss.universe), 1.0), text=f"{ss.next}/{len(ss.universe)}")
            if ss.next < len(ss.universe):
                finish(True)                      # solo el veredicto (rápido) para el historial de candidatos
        bar.empty()
        with st.spinner("Calculando con todas las criptos acumuladas…"):
            ss.R = finish(False)
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        run_lot(lot)
        ss.R = finish(False)
    if c4.button("🔄 Recalcular con este H/K") and ss.raw:
        with st.spinner("Calculando…"):
            ss.R = finish(False)
    if c5.button("🗑 Reiniciar"):
        for k in ("raw", "batches", "fails", "hist", "universe"):
            ss[k] = {} if k == "raw" else []
        ss.next, ss.R, ss.uni_label = 0, None, ""
        st.rerun()
    n = len(universe)
    st.progress(min(ss.next / n, 1.0) if n else 0.0,
                text=f"{min(ss.next, n)}/{n} procesadas · {len(ss.raw)} con datos suficientes · {len(set(ss.fails))} sin datos · {len(ss.batches)} lotes")
    R = ss.R
    if R is None:
        st.info("Apretá **▶ Procesar próximo lote**. Cada lote suma criptos y el veredicto se recalcula con todas las acumuladas.")
        return
    if R.get("error"):
        st.info(R["error"] + " Procesá más lotes.")
        return
    if R["H"] != H or R["K"] != K:
        st.warning(f"Los resultados son de H={R['H']} y K={R['K']}. Si cambiaste el horizonte o el umbral, apretá **🔄 Recalcular con este H/K** (suma pruebas).")
    pers = [p for p in PERIODS if unlock or not p.startswith("Reservado")]
    st.write(f"{len(R['assets'])} criptos · {R['rows']:,} días-cripto · {R['date_min']} → {R['date_max']} · movimiento grande = más de **{R['K']}** desvíos en **{R['H']}** días · "
             f"pruebas de este laboratorio: **{N_TESTS}** ({len(CKEYS)} patrones × 3 resultados) por cada combinación de H y K · umbral FUERTE: z ≥ **{Z_CRIT:.2f}** (corregido por pruebas múltiples) en Diseño y Validación")
    if R["fails"]:
        st.caption("Sin datos suficientes: " + ", ".join(sorted(set(R["fails"]))))
    if not unlock:
        st.info("🔒 El período RESERVADO está oculto.")
    t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Veredicto", "Candidatos por lote", "Detalle por período", "Antes del movimiento", "Modelo", "Escáner actual", "Notas"])

    with t1:
        vt = verdict_table(R["tabs"], unlock)
        if vt.empty:
            st.info("No hay datos suficientes en Diseño y Validación.")
        else:
            nf, nc = int((vt["Veredicto"] == "FUERTE").sum()), int((vt["Veredicto"] == "CANDIDATO").sum())
            nr = int((vt["Veredicto"] == "REDUCE (filtro)").sum())
            st.subheader(f"FUERTE: {nf} · CANDIDATO: {nc} · REDUCE: {nr} · de {len(vt)} pruebas")
            for lab, ttl in (("Suba grande", "Anticipan una SUBA grande"), ("Caída grande", "Anticipan una CAÍDA grande"),
                             ("Movimiento grande (suba o caída)", "Anticipan un movimiento grande (sin dirección)")):
                sel = vt[(vt["Resultado"] == lab) & vt["Veredicto"].isin(["FUERTE", "CANDIDATO"])]
                if len(sel):
                    st.markdown(f"**{ttl}:** " + " · ".join(
                        f"{r['Patrón'].split(' · ')[0]} ({r['Veredicto']}{', con dirección' if r['Dirección'] == 'SÍ' else (', solo magnitud' if r['Dirección'] == 'solo magnitud' else '')})"
                        for _, r in sel.iterrows()))
                else:
                    st.markdown(f"**{ttl}:** ninguno todavía")
            show_df(fmt(vt), hide_index=True)
            st.download_button("⬇ CSV", vt.to_csv(index=False).encode("utf-8-sig"), "sly_patrones_veredicto.csv", "text/csv")

    with t2:
        st.write("**Acumulación de candidatos.** Cada fila es el veredicto después de sumar un lote (* = anticipa dirección, no solo magnitud). Un candidato que aparece y se queda a medida que entran criptos nuevas es más creíble que uno que viene y va.")
        show_df(pd.DataFrame(ss.hist), hide_index=True)
        st.write("**Replicación lote a lote.** Cada lote es una muestra de criptos distinta. «Replica» = el lift es ≥ 1,25 en al menos 60% de los lotes con datos suficientes (Diseño + Validación juntos).")
        rep = R.get("rep")
        vt2 = verdict_table(R["tabs"], False)
        if rep is not None and len(rep) and not vt2.empty:
            cand = vt2[vt2["Veredicto"].isin(["FUERTE", "CANDIDATO"])][["Patrón", "Resultado", "Veredicto"]]
            m = cand.merge(rep.drop(columns=["key", "out"]), on=["Patrón", "Resultado"], how="left")
            if len(m):
                show_df(m, hide_index=True)
            else:
                st.info("Todavía no hay candidatos para mostrar su replicación.")
            with st.expander("Replicación de todos los patrones"):
                show_df(rep.drop(columns=["key", "out"]), hide_index=True)

    with t3:
        pn = st.selectbox("Período", pers, key="pn_d")
        out = st.selectbox("Resultado", [o[1] for o in OUT], key="out_d")
        tb = R["tabs"].get(pn)
        if tb is not None and not tb.empty:
            x = tb[tb["Resultado"] == out].drop(columns=["Período", "key", "out", "Resultado"])
            show_df(fmt(x.sort_values("Lift", ascending=False)), hide_index=True)

    with t4:
        es, cnt = R["es"], R["es_n"]
        st.write("Promedio de cada indicador en los 30 días **previos** a la señal (día 0 = cierre de la señal), agrupando señales que terminaron en suba grande, caída grande o nada. "
                 f"Solo Diseño y Validación · señales: suba {cnt['Antes de SUBA grande']:,} · caída {cnt['Antes de CAÍDA grande']:,} · sin movimiento {cnt['Sin movimiento grande']:,}")
        try:
            import altair as alt
            for ind in es["Indicador"].unique():
                st.caption(ind)
                d = es[es["Indicador"] == ind]
                st.altair_chart(alt.Chart(d).mark_line().encode(x=alt.X("Días antes:Q", title="Días antes de la señal"),
                                y=alt.Y("Promedio:Q", scale=alt.Scale(zero=False), title=None), color="Grupo:N"), use_container_width=True)
        except Exception:
            for ind in es["Indicador"].unique():
                st.caption(ind)
                st.line_chart(es[es["Indicador"] == ind].pivot(index="Días antes", columns="Grupo", values="Promedio"))

    with t5:
        st.write("Regresión logística entrenada **solo con Diseño** y aplicada sin reentrenar a Validación (y Reservado si lo abrís). "
                 "«Lift del 10%» = cuántas veces más frecuente es el movimiento entre los días en que el modelo da la probabilidad más alta. "
                 "«DEMOSTRADA» exige AUC con límite inferior > 0,5 **y** lift con límite inferior > 1 fuera de muestra.")
        mt = R["model"]
        mt = mt[mt["Período"].str.startswith(tuple(p.split(" ")[0] for p in pers))] if len(mt) else mt
        show_df(fmt(mt, 3), hide_index=True)
        with st.expander("Coeficientes (Diseño)"):
            show_df(fmt(R["coef"], 3), hide_index=True)

    with t6:
        mt = R["model"]
        vv = mt[(mt["Período"].str.startswith("Validación")) & (mt["Resultado"] == OUT[0][1])]
        if len(vv):
            st.write(f"Estado del modelo fuera de muestra (movimiento grande): **{vv.iloc[0]['Capacidad']}** · AUC {vv.iloc[0]['AUC']:.3f} "
                     f"[{vv.iloc[0]['AUC IC90 bajo']:.3f} – {vv.iloc[0]['AUC IC90 alto']:.3f}]")
        st.caption("El escáner usa el mismo modelo reentrenado con Diseño + Validación. «× la normal» = probabilidad estimada ÷ frecuencia histórica. Si el modelo no demostró capacidad, tomalo como descripción del estado actual, no como señal.")
        show_df(fmt(R["scan"], 2), hide_index=True)
        st.download_button("⬇ CSV", R["scan"].to_csv(index=False).encode("utf-8-sig"), "sly_patrones_escaner.csv", "text/csv")
        st.subheader("Un patrón, cripto por cripto")
        st.caption("Elegí un patrón (por ejemplo el CANDIDATO del Veredicto) y mirá en qué criptos apareció, qué pasó después y cuáles tienen una señal reciente. "
                   "Un pico de volumen dura un día, por eso se mira si hubo señal dentro de los últimos H días.")
        kk = st.selectbox("Patrón", CKEYS, index=CKEYS.index("VSPK_G"), format_func=lambda k: f"{k} · {CONDS[k]}", key="pk")
        pa = pattern_by_asset(R["P"], kk, R["H"])
        rec = pa[pa["Señal reciente (dentro de H días)"] == "SÍ"]
        st.markdown("**Con señal reciente:** " + (", ".join(f"{r['Cripto']} (hace {r['Días desde la última']} d)" for _, r in rec.iterrows()) if len(rec) else "ninguna"))
        show_df(fmt(pa, 1), hide_index=True)

    with t7:
        st.markdown("""
**Cómo leerlo**
- **Lift** = frecuencia del movimiento cuando aparece el patrón ÷ frecuencia normal. 1,0 = el patrón no dice nada; 2,0 = el movimiento es el doble de frecuente.
- **z** sale de un bootstrap por bloques de ~63 días: remueve el efecto de ventanas superpuestas (días vecinos comparten casi el mismo futuro) y de que las criptos se mueven juntas.
- **FUERTE** exige lift ≥ 1,25 y z ≥ umbral corregido por pruebas múltiples en **Diseño y Validación**. **CANDIDATO**: z ≥ 2 en ambos. **REDUCE**: el patrón vuelve el movimiento mucho menos probable (sirve de filtro).
- **Dirección:** para «Suba grande» y «Caída grande» la columna «Dirección» compara con el lado opuesto. Si el patrón también aumenta la frecuencia del movimiento contrario, anticipa **magnitud** (viene un movimiento fuerte) y no dirección: «solo magnitud». «SÍ» exige que su lado sea al menos 1,25 veces más fuerte que el opuesto en Diseño y en Validación.
- Una cosa es predecir que habrá un movimiento grande (magnitud, más predecible porque la volatilidad se agrupa) y otra hacia dónde irá (dirección, mucho más difícil). Mirá «Suba grande» y «Caída grande» por separado.
- **Lotes:** el veredicto se recalcula con todas las criptos acumuladas. Además cada lote es una muestra distinta: si un patrón sigue siendo candidato y además replica en la mayoría de los lotes, es mucho más creíble.

**Datos**
- Binance (endpoint público de datos de mercado) o KuCoin como respaldo. El volumen es el monto operado en USDT. La vela del día en curso se descarta porque está incompleta.
- La lista automática son los pares spot contra USDT que hoy se operan en Binance, de mayor a menor volumen. Excluye estables y monedas envueltas.

**Límites**
- **Sesgo de supervivencia fuerte**: solo están las criptos que se operan hoy; las deslistadas no. Eso infla las subas grandes históricas.
- Mercado muy concentrado en un solo factor: muchas criptos no son muchas observaciones independientes. El bootstrap por bloques lo corrige en parte, pero con pocos años la Validación tiene intervalos anchos.
- El resultado se mide desde el cierre de la señal; en la práctica pagarías costos y deslizamiento (no incluidos: este laboratorio mide patrones, no una estrategia con costos).
- Las criptos nuevas tienen poca historia: aportan solo a Validación o al Reservado.
- El Reservado (≥2024) se usa una sola vez, con un patrón elegido antes.
""")


if __name__ == "__main__":
    main()
