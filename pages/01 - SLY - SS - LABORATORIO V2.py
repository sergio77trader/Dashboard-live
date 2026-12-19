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
Datos: yfinance (diario, UTC). Informativo, no es recomendación de inversión.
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
    ix = pd.date_range(end=pd.Timestamp(dt.date.today()), periods=n, freq="D")
    s = np.sqrt(var_u)
    hi = c * np.exp(np.abs(r) * rng.uniform(0.2, 1.0, n) + 0.4 * s * rng.uniform(0, 1, n))
    lo = c * np.exp(-np.abs(r) * rng.uniform(0.2, 1.0, n) - 0.4 * s * rng.uniform(0, 1, n))
    vol = 1e6 * np.exp(rng.normal(0, 0.35, n)) * (0.5 + np.abs(r) / s)
    return pd.DataFrame({"Open": np.r_[c[0], c[:-1]], "High": hi, "Low": lo, "Close": c, "Volume": vol}, index=ix)


def load_ohlcv(tickers, demo):
    out, fails = {}, []
    if demo:
        for t in tickers:
            out[t] = demo_ohlcv(zlib.crc32(t.encode()))
        return out, fails
    if yf is None:
        return out, list(tickers)
    for k in range(0, len(tickers), 25):
        part = list(tickers[k:k + 25])
        try:
            raw = yf.download(part, period="max", interval="1d", auto_adjust=True, group_by="ticker", threads=True, progress=False)
        except Exception:
            raw = None
        for t in part:
            try:
                x = (raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw)[["Open", "High", "Low", "Close", "Volume"]]
                x = x.dropna(subset=["Close"]).astype(float)
                x.index = pd.DatetimeIndex(x.index).tz_localize(None).normalize()
                x = x[~x.index.duplicated(keep="last")]
                if len(x) < MIN_ROWS + 380:
                    raise ValueError
                out[t] = x
            except Exception:
                fails.append(t)
    return out, fails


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
    res = pd.DataFrame({"Patrón": m["Patrón_d"], "Resultado": m["Resultado_d"],
                        "Lift Diseño": m["Lift_d"], "z Diseño": m["z_d"], "Lift Validación": m["Lift_v"], "z Validación": m["z_v"],
                        "Eventos Diseño": m["Eventos con patrón_d"], "Eventos Validación": m["Eventos con patrón_v"], "Veredicto": ver})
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
            alo, ahi = auc_boot(y, s, b)
            top = (s >= np.quantile(s, 0.9)).astype(float)
            pt, lo, hi, z = boot_lift(np.bincount(b, weights=top)[:, None], np.bincount(b, weights=top * y)[:, None],
                                      N0, np.bincount(b, weights=y), seed=7)
            insample = pname == DNAME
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


# ============================== CÁLCULO COMPLETO ==============================
def compute(data, H, K, fails=()):
    P = pool(data, H, K)
    if P is None:
        return {"error": "Menos de 3 criptos con datos suficientes."}
    okX = np.isfinite(P[XC].values).all(1)
    tabs = {pn: cond_table(P, pn, rg) for pn, rg in PERIODS.items()}
    d_end = PERIODS[DNAME][1]
    mdl_d, _ = train_models(P, H, d_end, okX)
    mt = model_table(P, H, mdl_d, okX)
    mdl_all, base_all = train_models(P, H, PERIODS[VNAME][1], okX)
    sc = scanner(P, mdl_all, base_all, okX)
    mk_es = (pmask(P, (None, PERIODS[VNAME][1])) & P["up"].notna().values)
    es, es_n = event_study(P, mk_es)
    return {"error": None, "tabs": tabs, "model": mt, "coef": coef_table(mdl_d), "scan": sc, "es": es, "es_n": es_n,
            "assets": sorted(P["asset"].unique()), "fails": list(fails), "date_min": P["date"].min().date(),
            "date_max": P["date"].max().date(), "rows": len(P), "H": H, "K": K,
            "P": P[["asset", "date", "up", "dn", "big"] + CKEYS]}


VERSION = "v3-2026-12-19"     # cambiar al modificar compute(): invalida resultados viejos guardados en caché


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def run_all(tickers, demo, H, K, ver):
    data, fails = load_ohlcv(list(tickers), demo)
    return compute(data, H, K, fails)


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
    st.title("SLY · Patrones previos a grandes movimientos · cripto")
    st.caption("¿Hay algo medible antes de una suba o caída grande? · diario · Diseño / Validación / Reservado · informativo, no es recomendación de inversión")
    ss = st.session_state
    with st.sidebar:
        H = st.selectbox("Horizonte del movimiento (días)", [10, 20, 40], index=1,
                         help="El movimiento se mide desde el cierre de la señal hasta H días después.")
        K = st.selectbox("«Grande» = más de … desvíos", [1.5, 2.0, 2.5], index=0,
                         help="Desvíos de la volatilidad habitual del último año, escalados a H días. 1,5 da más eventos (sobre todo de caída) y es el valor recomendado; 2,0 exige movimientos más extremos. Cada combinación de H y K que corras suma pruebas: anotala.")
        demo = st.checkbox("Modo demo (datos SINTÉTICOS, solo para probar)", value=(yf is None))
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False, help="Solo UNA vez, con un patrón ya elegido en Diseño y Validación.")
        with st.expander("Lista de criptos"):
            txt = st.text_area("Una por línea (formato Yahoo, ej. BTC-USD)", "\n".join(CRYPTO), height=240)
    tickers = tuple(dict.fromkeys(t.strip().upper() for t in txt.replace(",", "\n").split("\n") if t.strip()))
    if st.button("▶ Analizar"):
        ss["params"] = (tickers, demo, H, K)
    if "params" not in ss:
        st.info("Elegí el horizonte y apretá **▶ Analizar**. Baja el historial completo de cada cripto (tarda un par de minutos la primera vez).")
        return
    if demo:
        st.warning("Datos SINTÉTICOS: los resultados no significan nada. Sirven solo para ver cómo se ve la app.")
    with st.spinner("Descargando y calculando…"):
        R = run_all(*ss["params"], VERSION)
    if R.get("error"):
        st.error(R["error"])
        return
    pers = [p for p in PERIODS if unlock or not p.startswith("Reservado")]
    st.write(f"{len(R['assets'])} criptos · {R['rows']:,} días-cripto · {R['date_min']} → {R['date_max']} · movimiento grande = más de **{R['K']}** desvíos en **{R['H']}** días · "
             f"pruebas de este laboratorio: **{N_TESTS}** ({len(CKEYS)} patrones × 3 resultados) · umbral FUERTE: z ≥ **{Z_CRIT:.2f}** (corregido por pruebas múltiples) en Diseño y Validación")
    if R["fails"]:
        st.caption("Sin datos suficientes: " + ", ".join(sorted(set(R["fails"]))))
    if not unlock:
        st.info("🔒 El período RESERVADO está oculto.")
    t1, t2, t3, t4, t5, t6 = st.tabs(["Veredicto", "Detalle por período", "Antes del movimiento", "Modelo", "Escáner actual", "Notas"])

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
                    st.markdown(f"**{ttl}:** " + " · ".join(f"{r['Patrón'].split(' · ')[0]} ({r['Veredicto']})" for _, r in sel.iterrows()))
                else:
                    st.markdown(f"**{ttl}:** ninguno todavía")
            show_df(fmt(vt), hide_index=True)
            st.download_button("⬇ CSV", vt.to_csv(index=False).encode("utf-8-sig"), "sly_patrones_veredicto.csv", "text/csv")

    with t2:
        pn = st.selectbox("Período", pers, key="pn_d")
        out = st.selectbox("Resultado", [o[1] for o in OUT], key="out_d")
        tb = R["tabs"].get(pn)
        if tb is not None and not tb.empty:
            x = tb[tb["Resultado"] == out].drop(columns=["Período", "key", "out", "Resultado"])
            show_df(fmt(x.sort_values("Lift", ascending=False)), hide_index=True)

    with t3:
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

    with t4:
        st.write("Regresión logística entrenada **solo con Diseño** y aplicada sin reentrenar a Validación (y Reservado si lo abrís). "
                 "«Lift del 10%» = cuántas veces más frecuente es el movimiento entre los días en que el modelo da la probabilidad más alta. "
                 "«DEMOSTRADA» exige AUC con límite inferior > 0,5 **y** lift con límite inferior > 1 fuera de muestra.")
        mt = R["model"]
        mt = mt[mt["Período"].str.startswith(tuple(p.split(" ")[0] for p in pers))] if len(mt) else mt
        show_df(fmt(mt, 3), hide_index=True)
        with st.expander("Coeficientes (Diseño)"):
            show_df(fmt(R["coef"], 3), hide_index=True)

    with t5:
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

    with t6:
        st.markdown("""
**Cómo leerlo**
- **Lift** = frecuencia del movimiento cuando aparece el patrón ÷ frecuencia normal. 1,0 = el patrón no dice nada; 2,0 = el movimiento es el doble de frecuente.
- **z** sale de un bootstrap por bloques de ~63 días: remueve el efecto de ventanas superpuestas (días vecinos comparten casi el mismo futuro) y de que las criptos se mueven juntas. Un z calculado como si cada día fuera independiente sería falsamente alto.
- **FUERTE** exige lift ≥ 1,25 y z ≥ umbral corregido por pruebas múltiples en **Diseño y Validación**. **CANDIDATO**: z ≥ 2 en ambos. **REDUCE**: el patrón vuelve el movimiento mucho menos probable (sirve de filtro).
- Una cosa es predecir que habrá un movimiento grande (magnitud, más predecible porque la volatilidad se agrupa) y otra hacia dónde irá (dirección, mucho más difícil). Mirá «Suba grande» y «Caída grande» por separado: un patrón que sube las dos por igual anticipa magnitud, no dirección.

**Límites**
- **Sesgo de supervivencia fuerte**: la lista son criptos que existen y son grandes hoy; las que murieron no están. Eso infla las subas grandes históricas.
- Mercado muy concentrado en un solo factor: 20 criptos no son 20 observaciones independientes. El bootstrap por bloques lo corrige en parte, pero con pocos años (la Validación son 2) los intervalos son anchos.
- El resultado se mide desde el cierre de la señal; en la práctica entrarías al cierre o a la apertura siguiente y pagarías costos y deslizamiento (no incluidos acá: este laboratorio mide patrones, no una estrategia con costos).
- Volumen de yfinance = volumen del agregador de precios, no de todo el mercado.
- El Reservado (≥2024) se usa una sola vez, con un patrón elegido antes.
""")


if __name__ == "__main__":
    main()
