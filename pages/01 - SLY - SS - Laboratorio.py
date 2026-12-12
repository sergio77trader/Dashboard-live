# -*- coding: utf-8 -*-
"""
SLY · LABORATORIO DE ESTRATEGIAS (acciones y cripto) · diario

Idea central: cada estrategia se mide CONTRA COMPRAR Y MANTENER LA MISMA ACCIÓN (o cripto), y se agrega sobre todo el universo
contra el promedio de comprar y mantener esas mismas acciones. Así el sesgo de supervivencia afecta igual a las dos partes
y lo que queda es el valor real de la regla (timing), no el haber elegido ganadoras de hoy.

Estrategias (largas / efectivo; señal al cierre, ejecución al cierre siguiente; costo por cambio de posición):
  E1 Tendencia      : comprado si cierra sobre su media de 200 días
  E2 Donchian 55/20 : compra al romper el máximo de cierres de 55 días; sale al perder el mínimo de 20 días
  E3 RSI(2) en alza : en tendencia alcista (cierre > SMA200), compra si RSI(2) < 10; sale cuando cierra sobre su SMA de 5 días
  E4 Momentum absoluto 12-1 : comprado si el retorno de hace 12 meses a hace 1 mes es positivo
  E5 Cerca del máximo de 52 semanas : comprado si el cierre está a menos de 10% de su máximo de 252 días
  E6 Estacional : comprado de noviembre a abril, efectivo de mayo a octubre
  E7 Volatilidad objetivo : exposición = volatilidad objetivo / volatilidad realizada de 20 días (tope 100%)
Controles (no son hipótesis): C0 siempre comprado (debe dar diferencia 0) · C1 timing aleatorio (calibra cuánto «ganaría» el azar).
Períodos: DISEÑO ≤ 2017 · VALIDACIÓN 2018–2023 · RESERVADO ≥ 2024 (oculto: UNA sola vez, solo con una candidata ya elegida).
Datos: yfinance (precios ajustados). Informativo, no es recomendación de inversión.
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

st.set_page_config(page_title="SLY · Laboratorio de estrategias", layout="wide")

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

LEVERAGED = {"LABU", "SOXL", "SOXS", "FAZ", "FAS", "TNA", "TQQQ", "SQQQ", "UPRO", "SPXS", "SPXL", "YINN", "TMF", "SVXY",
             "TECL", "FNGU", "BITX", "SETH", "TSLL", "NVDL", "AMZU", "SSO", "UGL", "VIXY", "SH", "PSQ", "TBT", "TBF"}
CRYPTO = ["BTC-USD", "ETH-USD", "BNB-USD", "XRP-USD", "ADA-USD", "SOL-USD", "DOGE-USD", "LTC-USD", "TRX-USD", "LINK-USD",
          "DOT-USD", "AVAX-USD", "XLM-USD", "BCH-USD", "ATOM-USD", "ETC-USD", "XMR-USD", "NEAR-USD", "UNI-USD", "ALGO-USD"]

# ============================== PARAMETROS ==============================
WARM = 260                      # días de calentamiento por activo (todas las estrategias parten del mismo día)
SMA_L, DON_IN, DON_OUT, RSI_N, RSI_BUY, SMA_X = 200, 55, 20, 2, 10, 5
CHUNK = 100
MODES = {
    "Acciones": dict(ppy=252, min_assets=50, per={"Diseño (≤2017)": (None, "2017-12-31"), "Validación (2018–2023)": ("2018-01-01", "2023-12-31"),
                                                  "Reservado (≥2024)": ("2024-01-01", None)}),
    "Cripto": dict(ppy=365, min_assets=8, per={"Diseño (≤2021)": (None, "2021-12-31"), "Validación (2022–2023)": ("2022-01-01", "2023-12-31"),
                                               "Reservado (≥2024)": ("2024-01-01", None)}),
}
STRATS = ["E1 · Tendencia SMA200", "E2 · Donchian 55/20", "E3 · RSI(2) en tendencia alcista", "E4 · Momentum absoluto 12-1",
          "E5 · Cerca del máximo de 52 semanas", "E6 · Estacional nov–abr", "E7 · Volatilidad objetivo"]
TARGET_VOL = {"Acciones": 0.15, "Cripto": 0.60}      # E7: volatilidad anual objetivo (fija, no optimizada)
NEAR_HIGH = 0.90                                     # E5: comprado si el cierre está a menos de 10% del máximo de 252 días
CONTROLS = ["C0 · Control siempre comprado", "C1 · Control timing aleatorio"]
BH = "Comprar y mantener (mismos activos)"
N_TESTS_PREV = 14


# ============================== SEÑALES ==============================
def sma(s, n):
    return s.rolling(n).mean()


def rsi_wilder(s, n):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(dn != 0, 100.0)


def state_machine(entry, exit_):
    """pos[t]=1 si entry[t] o (pos[t-1]=1 y no exit[t]). Entrada tiene prioridad solo estando fuera."""
    e, x = np.asarray(entry, bool), np.asarray(exit_, bool)
    pos = np.zeros(len(e))
    p = 0.0
    for i in range(len(e)):
        if p == 0.0:
            if e[i]:
                p = 1.0
        else:
            if x[i]:
                p = 0.0
        pos[i] = p
    return pos


def positions(c, seed=0, target=0.15, ppy=252):
    """Posición decidida al cierre de cada día con datos hasta ese día (sin mirar adelante)."""
    out = {}
    s200 = sma(c, SMA_L)
    out[STRATS[0]] = (c > s200).astype(float).where(s200.notna(), 0.0)
    hi = c.shift(1).rolling(DON_IN).max()
    lo = c.shift(1).rolling(DON_OUT).min()
    out[STRATS[1]] = pd.Series(state_machine((c > hi).values, (c < lo).values), index=c.index)
    r2 = rsi_wilder(c, RSI_N)
    up = (c > s200)
    out[STRATS[2]] = pd.Series(state_machine(((r2 < RSI_BUY) & up).values, (c > sma(c, SMA_X)).values), index=c.index)
    mom = c.shift(21) / c.shift(252) - 1
    out[STRATS[3]] = (mom > 0).astype(float).where(mom.notna(), 0.0)
    hi252 = c.rolling(252).max()
    out[STRATS[4]] = (c >= NEAR_HIGH * hi252).astype(float).where(hi252.notna(), 0.0)
    out[STRATS[5]] = pd.Series(c.index.month.isin([11, 12, 1, 2, 3, 4]).astype(float), index=c.index)
    vol = c.pct_change().rolling(20).std() * np.sqrt(ppy)
    out[STRATS[6]] = (target / vol).clip(upper=1.0).where(vol.notna() & (vol > 0), 0.0)
    out[CONTROLS[0]] = pd.Series(1.0, index=c.index)
    rng = np.random.default_rng(seed)
    blocks = np.repeat(rng.integers(0, 2, len(c) // 20 + 2), 20)[:len(c)]      # bloques de ~20 días, 50% del tiempo
    out[CONTROLS[1]] = pd.Series(blocks.astype(float), index=c.index)
    return out


def strat_returns(c, pos, cost_pct):
    """Retorno diario: la posición decidida al cierre t se ejecuta al cierre t+1 y rinde desde t+2 (conservador). Costo en el día de ejecución."""
    ret = c.pct_change()
    eff = pos.shift(2).fillna(0.0)
    cost = eff.diff().abs().fillna(0.0) * (cost_pct / 100.0)
    return (eff * ret - cost)


def analyze(c, cost_pct, seed, target=0.15, ppy=252):
    c = c.dropna().astype(float)
    c = c[c > 0]
    if len(c) < WARM + 250:
        return None
    pos = positions(c, seed, target, ppy)
    ret = c.pct_change()
    out = {BH: ret.iloc[WARM:]}
    exp = {}
    for k, p in pos.items():
        out[k] = strat_returns(c, p, cost_pct).iloc[WARM:]
        exp[k] = float(p.shift(2).fillna(0.0).iloc[WARM:].mean())
    return out, exp


# ============================== ESTADISTICA ==============================
def stats_d(r, ppy):
    r = r.dropna()
    if len(r) < ppy:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / ppy
    vol = r.std() * np.sqrt(ppy) * 100
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    return {"Retorno anual %": cagr, "Volat. anual %": vol, "Peor caída %": (eq / eq.cummax() - 1).min() * 100,
            "Retorno/Volat.": (r.mean() * ppy * 100) / vol if vol > 0 else np.nan, "Años": yrs}


def monthly(r):
    return (1 + r.dropna()).groupby(r.dropna().index.to_period("M")).prod() - 1


def t_excess(rs, rb):
    ex = (monthly(rs) - monthly(rb)).dropna()
    if len(ex) < 24 or ex.std() == 0:
        return np.nan
    return float(ex.mean() / (ex.std() / np.sqrt(len(ex))))


def alpha_beta(rs, rb):
    """Regresión mensual rs = alfa + beta·rb. Devuelve alfa anual %, t(alfa), beta. Mide timing por encima de simplemente tener menos exposición."""
    m = pd.concat([monthly(rs), monthly(rb)], axis=1).dropna()
    if len(m) < 24:
        return np.nan, np.nan, np.nan
    y, x = m.iloc[:, 0].values, m.iloc[:, 1].values
    X = np.column_stack([np.ones(len(x)), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ coef
    s2 = res @ res / (len(y) - 2)
    if s2 < 1e-14:                       # ajuste perfecto (p. ej. el control siempre comprado): el t no tiene sentido
        return float(coef[0] * 12 * 100), np.nan, float(coef[1])
    cov = s2 * np.linalg.inv(X.T @ X)
    se_a = float(np.sqrt(cov[0, 0]))
    return float(coef[0] * 12 * 100), (float(coef[0] / se_a) if se_a > 0 else np.nan), float(coef[1])


def slice_per(df, per):
    a, b = per
    if a:
        df = df[df.index >= pd.Timestamp(a)]
    if b:
        df = df[df.index <= pd.Timestamp(b)]
    return df


def ew_portfolio(panel, min_assets):
    cnt = panel.notna().sum(axis=1)
    p = panel.mean(axis=1)
    return p[cnt >= min_assets]


def per_asset_frac(ps, pb, ppy):
    """% de activos donde la estrategia mejora el retorno/volatilidad de comprar y mantener."""
    ok = (ps.notna().sum() >= ppy) & (pb.notna().sum() >= ppy)
    rv = lambda p: p.mean() * ppy / (p.std() * np.sqrt(ppy))
    d = (rv(ps) - rv(pb))[ok].replace([np.inf, -np.inf], np.nan).dropna()
    return float((d > 0).mean() * 100) if len(d) else np.nan, float(d.median()) if len(d) else np.nan, len(d)


def evaluate(panels, exps, mode, pers):
    cfg = MODES[mode]
    ppy, mn = cfg["ppy"], cfg["min_assets"]
    rows, curves = [], {}
    for pname in pers:
        per = cfg["per"][pname]
        pb_panel = slice_per(panels[BH], per)
        bh = ew_portfolio(pb_panel, mn)
        if len(bh) < ppy:
            continue
        sb = stats_d(bh, ppy)
        rows.append({"Período": pname, "Estrategia": BH, **sb})
        curves[(pname, BH)] = (1 + bh).cumprod()
        for k in STRATS + CONTROLS:
            ps_panel = slice_per(panels[k], per)
            sp = ew_portfolio(ps_panel, mn).reindex(bh.index)
            ss_ = stats_d(sp, ppy)
            if not ss_:
                continue
            frac, med, na = per_asset_frac(ps_panel, pb_panel, ppy)
            al, ta, be = alpha_beta(sp, bh)
            rows.append({"Período": pname, "Estrategia": k, **ss_,
                         "Δ Retorno/Volat. vs B&H": ss_["Retorno/Volat."] - sb["Retorno/Volat."],
                         "Δ Peor caída (pts)": ss_["Peor caída %"] - sb["Peor caída %"],
                         "Alfa anual % (ajustado por beta)": al, "t alfa": ta, "Beta vs B&H": be,
                         "t exceso vs B&H": t_excess(sp, bh), "% activos que mejoran": frac, "Δ R/V mediano por activo": med,
                         "Exposición %": float(np.mean([exps[t].get(k, np.nan) for t in exps])) * 100})
            curves[(pname, k)] = (1 + sp.dropna()).cumprod()
    return pd.DataFrame(rows), curves


def verdicts(tb, pers_design_val):
    out = []
    for k in STRATS:
        r = tb[(tb["Estrategia"] == k) & (tb["Período"].isin(pers_design_val))]
        if len(r) < len(pers_design_val):
            continue
        al, ta, dr = r["Alfa anual % (ajustado por beta)"].values, r["t alfa"].values, r["Δ Retorno/Volat. vs B&H"].values
        ok_dir = bool((al > 0).all())
        v = "FUERTE" if ok_dir and (ta >= 3).all() else ("CANDIDATA" if ok_dir and (ta >= 2).all() else "NO PASA")
        out.append({"Estrategia": k, "Alfa % (Diseño, Valid.)": " / ".join(f"{x:+.1f}" for x in al),
                    "t alfa (Diseño, Valid.)": " / ".join(f"{x:+.1f}" for x in ta),
                    "Δ R/V (Diseño, Valid.)": " / ".join(f"{x:+.2f}" for x in dr), "Veredicto": v})
    return pd.DataFrame(out)


# ============================== DATOS ==============================
def demo_close(seed, n=5200):
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0004, 0.018, n)
    ix = pd.bdate_range(end=pd.Timestamp(dt.date.today()), periods=n)
    return pd.Series(100 * np.exp(np.cumsum(r)), index=ix)


def download(tickers, period, demo, progress=None, daily365=False):
    out, fails = {}, []
    if demo:
        for t in tickers:
            out[t] = demo_close(zlib.crc32(t.encode()))
        return out, fails
    if yf is None:
        return out, list(tickers)
    for k in range(0, len(tickers), CHUNK):
        part = list(tickers[k:k + CHUNK])
        try:
            raw = yf.download(part, period=period, interval="1d", auto_adjust=True, group_by="ticker", threads=True, progress=False)
        except Exception:
            raw = None
        for t in part:
            try:
                x = (raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw)["Close"].dropna()
                x.index = pd.DatetimeIndex(x.index).tz_localize(None)
                if len(x) < WARM + 250:
                    raise ValueError
                out[t] = x.astype(float)
            except Exception:
                fails.append(t)
        if progress:
            progress(min(k + CHUNK, len(tickers)) / len(tickers))
    return out, fails


def scan(tickers, period, demo, cost_pct, progress=None, mode="Acciones"):
    data, fails = download(tickers, period, demo, progress)
    res, exps = {}, {}
    for t, c in data.items():
        a = analyze(c, cost_pct, zlib.crc32(t.encode()), TARGET_VOL[mode], MODES[mode]["ppy"])
        if a is None:
            fails.append(t)
            continue
        res[t], exps[t] = a
    return res, exps, fails


def build_panels(res):
    keys = [BH] + STRATS + CONTROLS
    return {k: pd.DataFrame({t: r[k].astype("float32") for t, r in res.items()}).sort_index() for k in keys}


# ============================== UI ==============================
def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


NUMF = ["Alfa anual % (ajustado por beta)", "t alfa", "Beta vs B&H", "Retorno anual %", "Volat. anual %", "Peor caída %", "Retorno/Volat.", "Δ Retorno/Volat. vs B&H", "Δ Peor caída (pts)", "t exceso vs B&H",
        "% activos que mejoran", "Δ R/V mediano por activo", "Exposición %", "Años"]


def main():
    st.title("SLY · Laboratorio de estrategias · acciones y cripto")
    st.caption("Cada estrategia contra comprar y mantener esos mismos activos · diario · períodos diseño / validación / reservado")
    ss = st.session_state
    for k, v in (("res", {}), ("exps", {}), ("fails", []), ("next", 0), ("mode_done", None)):
        ss.setdefault(k, v)
    with st.sidebar:
        mode = st.selectbox("Mercado", list(MODES.keys()), index=0,
                            help="Cripto: usalo recién con estrategias que ya pasaron en acciones (validación fuera de muestra).")
        size = st.number_input("Tamaño de lote", 20, 500, 500, 20)
        period = st.selectbox("Historial a bajar", ["max", "20y", "15y"], index=0)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        cost = st.number_input("Costo por operación (% por lado)", 0.0, 2.0, 0.1, 0.05,
                               help="0,1% es optimista para CEDEARs (0,5–1%) y razonable para cripto en exchanges grandes (0,1%).")
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False, help="Solo UNA vez, con una candidata ya elegida en Diseño y Validación.")
    if ss.mode_done not in (None, mode):
        ss.res, ss.exps, ss.fails, ss.next = {}, {}, [], 0
    ss.mode_done = mode
    universe = [t for t in TICKERS if t not in LEVERAGED] if mode == "Acciones" else CRYPTO
    n = len(universe)

    def add(r):
        res, exps, f = r
        ss.res.update(res)
        ss.exps.update(exps)
        ss.fails += f

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("▶ Escanear próximo lote"):
        lot = universe[ss.next: ss.next + int(size)]
        if lot:
            bar = st.progress(0.0, text=f"Lote {ss.next + 1}–{ss.next + len(lot)} de {n}…")
            add(scan(lot, period, demo, cost, lambda p: bar.progress(p), mode=mode))
            ss.next += len(lot)
            bar.empty()
    if c2.button("⏩ Escanear todo lo que falta"):
        bar = st.progress(0.0, text="Escaneando…")
        while ss.next < n:
            lot = universe[ss.next: ss.next + int(size)]
            add(scan(lot, period, demo, cost, mode=mode))
            ss.next += len(lot)
            bar.progress(min(ss.next / n, 1.0))
        bar.empty()
    if c3.button("🔁 Reintentar fallidos") and ss.fails:
        lot, ss.fails = list(dict.fromkeys(ss.fails)), []
        add(scan(lot, period, demo, cost, mode=mode))
    if c4.button("🗑 Reiniciar"):
        ss.res, ss.exps, ss.fails, ss.next = {}, {}, [], 0
        st.rerun()
    st.progress(min(ss.next / n, 1.0), text=f"{min(ss.next, n)}/{n} procesados · {len(ss.res)} activos con datos suficientes · {len(set(ss.fails))} sin datos")
    cfg = MODES[mode]
    if len(ss.res) < cfg["min_assets"]:
        st.info("Escaneá más lotes.")
        return
    panels = build_panels(ss.res)
    pers = [p for p in cfg["per"] if unlock or not p.startswith("Reservado")]
    tb, curves = evaluate(panels, ss.exps, mode, pers)
    dv = [p for p in pers if not p.startswith("Reservado")]
    st.write(f"{len(ss.res)} activos · estrategias evaluadas: **{len(STRATS)}** (E1–E{len(STRATS)}) · pruebas acumuladas: **{N_TESTS_PREV + len(STRATS)}** (cada mercado cuenta aparte) · "
             f"umbral sugerido: t del alfa ≥ 3 en Diseño y en Validación")
    if not unlock:
        st.info("🔒 El período RESERVADO está oculto.")
    if len(tb):
        st.subheader("Veredicto (solo Diseño y Validación)")
        show_df(verdicts(tb, dv), hide_index=True)
        st.subheader("Detalle")
        show_df(tb, hide_index=True, column_config={c: st.column_config.NumberColumn(format="%.2f") for c in NUMF})
        st.download_button("⬇ CSV", tb.to_csv(index=False).encode("utf-8-sig"), "sly_estrategias.csv", "text/csv")
        for pn in pers:
            cs = {k: v for (p_, k), v in curves.items() if p_ == pn and not k.startswith("C0")}
            if cs:
                st.caption(f"Crecimiento de 1 USD (log) · {pn}")
                df_c = pd.DataFrame(cs)
                try:
                    import altair as alt
                    lg = df_c.reset_index()
                    lg = lg.rename(columns={lg.columns[0]: "Fecha"}).melt("Fecha", var_name="Estrategia", value_name="Capital").dropna()
                    st.altair_chart(alt.Chart(lg).mark_line().encode(x=alt.X("Fecha:T", title=None),
                                    y=alt.Y("Capital:Q", scale=alt.Scale(type="log"), title="Capital (log)"), color="Estrategia:N"),
                                    use_container_width=True)
                except Exception:
                    st.line_chart(np.log10(df_c))
        with st.expander("Por activo (período a elegir)"):
            pn = st.selectbox("Período", pers, key="pn")
            kk = st.selectbox("Estrategia", STRATS, key="kk")
            per = cfg["per"][pn]
            a, b = slice_per(panels[kk], per), slice_per(panels[BH], per)
            rows = []
            for t in a.columns:
                x, y = a[t].dropna(), b[t].dropna()
                if len(x) >= cfg["ppy"]:
                    sx, sy = stats_d(x, cfg["ppy"]), stats_d(y, cfg["ppy"])
                    rows.append({"Activo": t, "R/V estrategia": sx["Retorno/Volat."], "R/V comprar y mantener": sy["Retorno/Volat."],
                                 "Peor caída estrategia %": sx["Peor caída %"], "Peor caída B&H %": sy["Peor caída %"],
                                 "Retorno anual estrategia %": sx["Retorno anual %"], "Retorno anual B&H %": sy["Retorno anual %"]})
            if rows:
                show_df(pd.DataFrame(rows).sort_values("R/V estrategia", ascending=False), hide_index=True)
    st.markdown("""
**Cómo leerlo.** El control **C0** (siempre comprado) debe dar diferencia 0 y t vacío/0: valida el motor. El control **C1** (timing aleatorio, mitad del tiempo) muestra cuánto «ganaría» el azar:
si una estrategia no se separa claramente de C1, no hay señal. El veredicto usa el **alfa ajustado por beta**: regresión mensual de la estrategia contra comprar y mantener. Una regla que solo está menos tiempo en el mercado tiene beta baja y alfa ≈ 0 (no es valor de timing, es menos riesgo);
solo un alfa positivo y significativo indica que la regla acierta cuándo estar adentro. «FUERTE» exige alfa > 0 y t ≥ 3 **en Diseño y Validación**; «CANDIDATA», t ≥ 2. Tras eso, y una sola vez, el Reservado.

Por qué contra comprar y mantener lo mismo: una regla que está parte del tiempo en efectivo casi siempre baja el retorno absoluto; lo que se evalúa es si mejora el retorno por unidad de riesgo y el peor drawdown **sin** perder demasiado retorno.
«Δ Peor caída (pts)» positivo = cae menos que comprar y mantener: es un beneficio de riesgo real, pero se puede replicar simplemente teniendo parte de la cartera en efectivo; no es ganancia extra.

**Límites.** Mismos activos en ambos lados, pero igual es lista de sobrevivientes (para cripto, monedas que aún existen) · ejecución al cierre siguiente, sin deslizamiento · efectivo sin rendimiento · activos correlacionados: el t-stat es optimista ·
informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
