"""
SLY | PROYECCIONES DE ANALISTAS
Precio objetivo mínimo / promedio / máximo y cantidad de analistas por acción (fuente: Yahoo Finance vía yfinance, gratis).

requirements.txt:  streamlit  pandas  numpy  yfinance  matplotlib  lxml  requests

Cómo se usa: elegís un lote -> "ACTUALIZAR Y ACUMULAR" (o "TODO") -> filtrás, ordenás y bajás el CSV.
Los precios objetivo son opiniones de analistas, no predicciones ni recomendaciones. Los datos de Yahoo pueden tener
retraso o errores, y no todos los tickers tienen cobertura (ETFs, cripto y small caps suelen no tener objetivo).
"""
import math
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf
except Exception:  # la app avisa en pantalla; el modo demo funciona igual
    yf = None

# ───────────────────────────── Universo ─────────────────────────────
# Tus ~500 tickers (los de tu script de opciones) ...
TICKERS_BASE = [
    "AAL", "AAP", "AAPL", "AAPU", "ABBV", "ABCL", "ABEV", "ABNB", "ABSI", "ABT", "ACN", "ACWI", "ADBE",
    "ADI", "ADM", "ADP", "AFRM", "AGNT", "AIQ", "ALAB", "AMAT", "AMC", "AMD", "AMGN", "AMZN", "AMZU", "AMZY",
    "ANET", "ANF", "AOK", "AOM", "APLD", "APLY", "APP", "ARGT", "ARKK", "ARM", "ASML", "ASPN", "ASTS", "AUR",
    "AVGO", "AVY", "AXON", "AXP", "B", "BA", "BABA", "BAC", "BAP", "BB", "BBAI", "BBAR", "BBD", "BG", "BIDU",
    "BIIB", "BIL", "BIOX", "BITI", "BITO", "BITX", "BK", "BKCH", "BKNG", "BKR", "BLDR", "BLK", "BLOK", "BMA",
    "BMNR", "BMRN", "BMY", "BN", "BND", "BNKK", "BOTZ", "BP", "BSV", "BVN", "BX", "BYND", "C", "CAT", "CCL",
    "CDNS", "CEG", "CELH", "CEPU", "CGC", "CL", "CLOV", "CMCSA", "CME", "CMG", "COIN", "COMP", "CONY", "COO",
    "COST", "CRCL", "CRESY", "CRM", "CRWD", "CSCO", "CVNA", "CVS", "CVX", "DAL", "DAPP", "DASH", "DAVA",
    "DBC", "DDOG", "DE", "DELL", "DGRO", "DHI", "DHR", "DIA", "DIS", "DJT", "DLTR", "DOCU", "DOW", "DPZ",
    "DUK", "DUOL", "DXYZ", "EA", "EAT", "EBAY", "ECH", "EDN", "EEM", "EETH", "EIX", "EL", "ELF", "EMB",
    "ENPH", "ENZL", "ETSY", "EVTL", "EWA", "EWJ", "EWS", "EWT", "EWW", "EWY", "EWZ", "F", "FAS", "FAZ",
    "FBL", "FDX", "FEZ", "FIG", "FISV", "FLIN", "FNGU", "FSLR", "FWONK", "FXI", "FXY", "GAUZ", "GD", "GDDY",
    "GDX", "GE", "GEHC", "GGAL", "GLD", "GLOB", "GM", "GME", "GOOGL", "GOVT", "GPN", "GPRK", "GRAB", "GRWG",
    "GS", "GTLB", "HAL", "HD", "HDV", "HELO", "HERO", "HIMS", "HLT", "HMC", "HOG", "HON", "HOOD", "HPE",
    "HRZN", "HSBC", "HSY", "HUBS", "HUT", "HYFM", "HYG", "IAU", "IBIT", "IBM", "ICE", "ICF", "IEF", "IEI",
    "IEO", "IFS", "IGPT", "IIPR", "IJH", "IJR", "INBS", "INDA", "INTC", "INTU", "IONQ", "IREN", "IRS",
    "ISRG", "ITA", "ITUB", "IWF", "IWM", "IYR", "JD", "JEPI", "JEPQ", "JMIA", "JNJ", "JOBY", "JPM", "KBH",
    "KDP", "KHC", "KLAC", "KMB", "KO", "KODK", "KULR", "LABU", "LAES", "LCID", "LEN", "LIN", "LLY", "LMND",
    "LMT", "LODE", "LOMA", "LOW", "LRCX", "LULU", "LUV", "MA", "MAGS", "MANU", "MAR", "MARA", "MCD", "MCHI",
    "MCO", "MDB", "MDLZ", "MELI", "META", "MKC", "MKL", "MMM", "MMSI", "MNST", "MO", "MRK", "MRNA", "MRVL",
    "MS", "MSFT", "MSFU", "MSI", "MSTR", "MSTY", "MTUM", "MU", "MUB", "NEE", "NEM", "NET", "NFLX", "NIO",
    "NKE", "NOC", "NOW", "NTES", "NU", "NVDA", "NVDL", "NVO", "NWTG", "O", "OKLO", "OMC", "ONON", "OPAD",
    "OPEN", "ORCL", "OSCR", "OTLY", "OWNB", "OXY", "PAGS", "PAM", "PANW", "PATH", "PBR", "PCAR", "PDBA",
    "PDD", "PEP", "PFE", "PFF", "PG", "PHO", "PINS", "PL", "PLBY", "PLTR", "PM", "POOL", "PSQ", "PSX",
    "PTON", "PYPL", "PYPY", "QBTS", "QCOM", "QNRX", "QQQ", "QQQM", "QSI", "QYLD", "RACE", "RCAT", "RCL",
    "RDDT", "REK", "RGTI", "RIOT", "RKLB", "RMAX", "RTX", "RYDE", "SATL", "SBET", "SBUX", "SCHD", "SCHF",
    "SCHH", "SCHW", "SCHX", "SEDG", "SETH", "SGOV", "SH", "SHEL", "SHOP", "SHY", "SLB", "SLV", "SMCI",
    "SMMT", "SNA", "SNAP", "SNOW", "SO", "SOFI", "SONY", "SOS", "SOUN", "SOXL", "SOXS", "SOXX", "SPGI",
    "SPMO", "SPOT", "SPXL", "SPXS", "SPY", "SPYD", "SPYG", "SQQQ", "SSO", "STLA", "STZ", "SUPV", "SVCO",
    "SVXY", "SWK", "SYM", "T", "TBF", "TBT", "TBX", "TEAM", "TECL", "TEM", "TGS", "TGT", "TLH", "TLRY",
    "TLT", "TM", "TMDX", "TMF", "TMO", "TMQ", "TMUS", "TNA", "TQQQ", "TS", "TSLA", "TSLL", "TSM", "TTEK",
    "TTT", "TTWO", "TWLO", "TX", "TXN", "TXRH", "UBER", "UGL", "UL", "ULTA", "UMAC", "UNCY", "UNH", "UNP",
    "UPRO", "UPS", "URA", "URBN", "URTH", "USO", "UUP", "UUUU", "V", "VALE", "VB", "VBR", "VEA", "VEEE",
    "VEGI", "VGIT", "VGT", "VHT", "VIG", "VIST", "VIXY", "VNQ", "VO", "VOO", "VRT", "VSCO", "VT", "VTI",
    "VTV", "VUG", "VWO", "VXUS", "VYM", "VZ", "WBD", "WFC", "WM", "WMT", "WST", "XLE", "XLF", "XLI", "XLK",
    "XLP", "XLRE", "XLV", "XLY", "XOM", "XP", "XPEV", "XYZ", "YBIT", "YINN", "YPF", "ZETA", "ZM",
]
# ... más ~400 adicionales (S&P 500 y otros líderes, ADRs, ETFs). Los que no tengan cobertura quedan como "Sin datos".
TICKERS_EXTRA = [
    "A", "AA", "ACGL", "ACHR", "ADSK", "AEE", "AEP", "AES", "AFL", "AI", "AIG", "AIZ", "AJG", "AKAM", "ALB",
    "ALGN", "ALL", "ALLE", "AMCR", "AME", "AMP", "AMT", "ANSS", "AON", "AOS", "APA", "APD", "APH", "APTV",
    "ARE", "ARKG", "ARKW", "ATO", "AVB", "AWK", "AZN", "AZO", "BALL", "BAX", "BBY", "BDX", "BE", "BEN",
    "BF-B", "BHP", "BIO", "BIRK", "BLDP", "BR", "BRK-B", "BRO", "BSX", "BTU", "BWA", "BXP", "CAG", "CAH",
    "CARR", "CART", "CAVA", "CB", "CBOE", "CBRE", "CCI", "CCJ", "CDW", "CE", "CF", "CFG", "CHD", "CHRW",
    "CHTR", "CI", "CINF", "CLF", "CLX", "CMI", "CMS", "CNC", "CNP", "COF", "COP", "COR", "CPAY", "CPB",
    "CPRT", "CPT", "CRL", "CRWV", "CSGP", "CSX", "CTAS", "CTRA", "CTSH", "CTVA", "CX", "CZR", "D", "DAY",
    "DD", "DECK", "DESP", "DFS", "DG", "DGX", "DLR", "DNN", "DOC", "DOV", "DRI", "DTE", "DVA", "DVN", "DXCM",
    "ECL", "ED", "EFA", "EFX", "EG", "ELV", "EMN", "EMR", "EOG", "EPAM", "EQIX", "EQR", "EQT", "ES", "ESS",
    "ETN", "ETR", "EVRG", "EW", "EXC", "EXPD", "EXPE", "EXR", "FANG", "FAST", "FCEL", "FCX", "FDS", "FE",
    "FFIV", "FI", "FICO", "FIS", "FITB", "FMC", "FMX", "FOX", "FOXA", "FRT", "FTNT", "FTV", "GDXJ", "GEN",
    "GEV", "GILD", "GIS", "GL", "GLW", "GNRC", "GOOG", "GPC", "GRMN", "GSK", "GWW", "HAS", "HBAN", "HCA",
    "HES", "HIG", "HII", "HOLX", "HPQ", "HRL", "HSIC", "HST", "HUBB", "HUM", "HWM", "IBB", "IDXX", "IEX",
    "IFF", "INCY", "INVH", "IP", "IPG", "IQV", "IR", "IRM", "IT", "ITW", "IVZ", "J", "JBHT", "JBL", "JCI",
    "JKHY", "JNPR", "K", "KEY", "KEYS", "KIM", "KKR", "KMI", "KMX", "KOF", "KR", "KVUE", "KWEB", "L", "LAC",
    "LDOS", "LEU", "LH", "LHX", "LI", "LKQ", "LNT", "LQD", "LUNR", "LVS", "LW", "LYB", "LYFT", "LYV", "MAA",
    "MAS", "MCHP", "MCK", "MDT", "MET", "MGM", "MHK", "MKTX", "MLM", "MMC", "MOH", "MOS", "MP", "MPC",
    "MPWR", "MSCI", "MTB", "MTCH", "MTD", "NCLH", "NDAQ", "NDSN", "NI", "NNE", "NOVA", "NRG", "NSC", "NTAP",
    "NTRS", "NUE", "NVR", "NWS", "NWSA", "NXE", "NXPI", "ODFL", "OKE", "OKTA", "ON", "ORLY", "OTIS", "PARA",
    "PAYC", "PAYX", "PCG", "PEG", "PFG", "PGR", "PH", "PHM", "PKG", "PLD", "PLUG", "PNC", "PNR", "PNW",
    "PODD", "PPG", "PPL", "PRU", "PSA", "PTC", "PWR", "QRVO", "RBLX", "REG", "REGN", "RF", "RIO", "RIVN",
    "RJF", "RKLT", "RL", "RMD", "ROK", "ROKU", "ROL", "ROP", "ROST", "RSG", "RUN", "RVTY", "SAP", "SBAC",
    "SHW", "SJM", "SMH", "SMR", "SNPS", "SNY", "SOLV", "SPG", "SQM", "SRE", "STE", "STLD", "STNE", "STT",
    "STX", "SW", "SWKS", "SYF", "SYK", "SYY", "TAP", "TCEHY", "TDG", "TDY", "TECH", "TEL", "TER", "TFC",
    "TFX", "TJX", "TLN", "TOST", "TPL", "TPR", "TRGP", "TRMB", "TROW", "TRV", "TSCO", "TSN", "TT", "TTE",
    "TXT", "TYL", "U", "UAL", "UDR", "UEC", "UHS", "UNG", "UPST", "URI", "USB", "VICI", "VLO", "VLTO", "VMC",
    "VRSK", "VRSN", "VRTX", "VST", "VTR", "VTRS", "WAB", "WAT", "WBA", "WDC", "WEC", "WELL", "WMB", "WRB",
    "WTW", "WY", "WYNN", "X", "XBI", "XEL", "XLB", "XLC", "XLU", "XYL", "YUM", "ZBH", "ZBRA", "ZS", "ZTS",
]


def universo_base():
    return sorted(set(TICKERS_BASE) | set(TICKERS_EXTRA))


def sp500_wikipedia():
    """Opcional: lista actual del S&P 500 desde Wikipedia (si la red lo permite)."""
    import requests
    from io import StringIO
    r = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    tb = pd.read_html(StringIO(r.text))[0]
    return [str(s).replace(".", "-") for s in tb["Symbol"]]


# ───────────────────────────── Datos ─────────────────────────────
def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:
        return None


def traer_yahoo(tk, reintentos=3):
    """Una fila por ticker. Usa .info (trae mínimo, máximo, promedio, mediana y cantidad de analistas)."""
    err = ""
    for k in range(reintentos):
        try:
            t = yf.Ticker(tk)
            info = t.info or {}
            if len(info) <= 2 and not info.get("currentPrice") and not info.get("regularMarketPrice"):
                raise RuntimeError("Yahoo no devolvió datos (bloqueo/límite de consultas o ticker inexistente)")
            px = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or _num(info.get("previousClose"))
            lo, hi = _num(info.get("targetLowPrice")), _num(info.get("targetHighPrice"))
            me, md = _num(info.get("targetMeanPrice")), _num(info.get("targetMedianPrice"))
            n = info.get("numberOfAnalystOpinions")
            if me is None and lo is None and hi is None:       # respaldo: tabla de objetivos
                try:
                    apt = t.analyst_price_targets or {}
                    lo, hi, me, md = _num(apt.get("low")), _num(apt.get("high")), _num(apt.get("mean")), _num(apt.get("median"))
                    px = px or _num(apt.get("current"))
                except Exception:
                    pass
            return dict(Ticker=tk, Nombre=info.get("shortName") or info.get("longName") or "", Sector=info.get("sector") or info.get("quoteType") or "",
                        Precio=px, Min=lo, Prom=me, Mediana=md, Max=hi, Analistas=int(n) if n else None,
                        Recomendacion=(info.get("recommendationKey") or "").replace("_", " "), Puntaje=_num(info.get("recommendationMean")),
                        MarketCap=_num(info.get("marketCap")))
        except Exception as e:
            err = str(e)[:100]
            time.sleep(2.0 * (k + 1))
    raise RuntimeError(err or "sin respuesta")


def demo_fila(tk):
    rng = np.random.default_rng(zlib.crc32(tk.encode()))
    if rng.random() < 0.12:
        return dict(Ticker=tk, Nombre="Demo " + tk, Sector="ETF", Precio=float(rng.uniform(20, 300)), Min=None, Prom=None, Mediana=None, Max=None,
                    Analistas=None, Recomendacion="", Puntaje=None, MarketCap=None)
    px = float(rng.uniform(5, 500))
    prom = px * float(rng.uniform(0.85, 1.5))
    return dict(Ticker=tk, Nombre="Demo " + tk, Sector=str(rng.choice(["Technology", "Financial Services", "Healthcare", "Energy", "Consumer Cyclical"])),
                Precio=px, Min=prom * float(rng.uniform(0.6, 0.95)), Prom=prom, Mediana=prom * 0.99, Max=prom * float(rng.uniform(1.05, 1.6)),
                Analistas=int(rng.integers(1, 45)), Recomendacion=str(rng.choice(["strong buy", "buy", "hold", "underperform"])),
                Puntaje=float(rng.uniform(1, 4)), MarketCap=float(px * rng.uniform(1e8, 5e9)))


def completar(f):
    px, lo, me, hi = f["Precio"], f["Min"], f["Prom"], f["Max"]
    up = lambda v: round((v / px - 1) * 100, 1) if (v and px) else None
    f["Upside_prom_%"], f["Upside_min_%"], f["Upside_max_%"] = up(me), up(lo), up(hi)
    f["Dispersion_%"] = round((hi - lo) / me * 100, 1) if (hi and lo and me) else None
    f["Cobertura"] = "Sí" if me else "Sin datos"
    return f


def traer_lote(lista, demo, workers=6, barra=None):
    filas, errs = [], {}
    if demo:
        for j, tk in enumerate(lista):
            filas.append(completar(demo_fila(tk)))
            if barra:
                barra.progress((j + 1) / len(lista), text="Demo %s" % tk)
        return filas, errs
    hechos = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {tk: ex.submit(traer_yahoo, tk) for tk in lista}
        for tk, fu in futs.items():
            try:
                filas.append(completar(fu.result()))
            except Exception as e:
                errs[tk] = str(e)[:100]
            hechos += 1
            if barra:
                barra.progress(hechos / len(lista), text="Procesando %s (%d/%d)" % (tk, hechos, len(lista)))
    return filas, errs


# ───────────────────────────── App ─────────────────────────────
def main():
    st.set_page_config(page_title="SLY Proyecciones", layout="wide")
    st.title("SLY · Proyecciones de analistas")
    st.caption("Precio objetivo mínimo / promedio / máximo y cantidad de analistas. Fuente: Yahoo Finance (gratis). "
               "Son opiniones de analistas, no predicciones ni recomendaciones.")
    S = st.session_state
    if "datos" not in S:
        S.datos, S.err, S.extra = {}, {}, []
    with st.sidebar:
        st.header("Configuración")
        fuente = st.selectbox("Fuente", ["Yahoo Finance", "Demo (sintético)"])
        if yf is None and fuente == "Yahoo Finance":
            st.error("Falta yfinance: agregalo a requirements.txt")
        st.subheader("1. Universo")
        st.caption("%d tickers incluidos (tus ~500 + extras)." % len(universo_base()))
        if st.button("➕ Sumar S&P 500 actual (Wikipedia)"):
            try:
                S.extra = sorted(set(S.extra) | set(sp500_wikipedia()))
                st.success("Sumados. Universo: %d" % len(sorted(set(universo_base()) | set(S.extra))))
            except Exception as e:
                st.error("No pude traer el S&P 500: %s" % e)
        propios = st.text_area("Tickers propios (separados por coma o espacio)", "", help="Se suman al universo. Ej: CRM, MSTR, NVDA")
        if propios.strip():
            S.extra = sorted(set(S.extra) | {t.strip().upper() for t in propios.replace(",", " ").split() if t.strip()})
        univ = sorted(set(universo_base()) | set(S.extra))
        st.subheader("2. Ejecución")
        lote_size = st.number_input("Tamaño de lote:", 20, 300, 100, 10)
        n_lotes = (len(univ) + int(lote_size) - 1) // int(lote_size)
        lote = st.selectbox("Seleccionar lote:", list(range(n_lotes)), format_func=lambda x: "Lote %d" % (x + 1))
        workers = st.slider("Consultas en paralelo", 1, 12, 3, help="Si Yahoo da errores 429 (demasiadas consultas), bajalo.")
        b1 = st.button("🚀 ACTUALIZAR Y ACUMULAR (lote)", type="primary")
        b2 = st.button("⏩ TODO el universo (tarda varios minutos)")
        if st.button("🗑️ Limpiar memoria"):
            S.datos, S.err = {}, {}
            st.rerun()
    demo = fuente.startswith("Demo")
    objetivo = None
    if b1:
        objetivo = univ[int(lote) * int(lote_size):(int(lote) + 1) * int(lote_size)]
    elif b2:
        objetivo = univ
    if objetivo:
        if yf is None and not demo:
            st.error("No está instalado yfinance.")
        else:
            barra = st.progress(0.0, text="Empezando...")
            # de a 100 para no saturar a Yahoo
            for k in range(0, len(objetivo), 100):
                filas, errs = traer_lote(objetivo[k:k + 100], demo, workers, barra)
                for f in filas:
                    S.datos[f["Ticker"]] = f
                    S.err.pop(f["Ticker"], None)
                S.err.update(errs)
                if not demo:
                    time.sleep(1.0)
            barra.empty()
            st.rerun()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Universo", len(univ))
    c2.metric("Consultados", len(S.datos))
    df = pd.DataFrame(list(S.datos.values()))
    con = int((df["Cobertura"] == "Sí").sum()) if len(df) else 0
    c3.metric("Con objetivo de analistas", con)
    c4.metric("Errores", len(S.err))
    if df.empty:
        st.info("👈 Elegí un lote y apretá ACTUALIZAR Y ACUMULAR.")
        return

    st.subheader("Filtros")
    f1, f2, f3, f4 = st.columns(4)
    min_an = f1.number_input("Mínimo de analistas", 0, 60, 3)
    up_min = f2.number_input("Upside promedio mínimo (%)", -100.0, 500.0, -100.0, 5.0)
    recs = sorted([r for r in df["Recomendacion"].dropna().unique() if r])
    sel_rec = f3.multiselect("Recomendación", recs)
    sectores = sorted([s for s in df["Sector"].dropna().unique() if s])
    sel_sec = f4.multiselect("Sector", sectores)
    busca = st.text_input("Buscar ticker o nombre", "")
    solo_cob = st.checkbox("Mostrar solo los que tienen objetivo", True)

    v = df.copy()
    if solo_cob:
        v = v[v["Cobertura"] == "Sí"]
    v = v[(v["Analistas"].fillna(0) >= min_an)]
    v = v[(v["Upside_prom_%"].fillna(-999) >= up_min) | (not solo_cob and v["Upside_prom_%"].isna())]
    if sel_rec:
        v = v[v["Recomendacion"].isin(sel_rec)]
    if sel_sec:
        v = v[v["Sector"].isin(sel_sec)]
    if busca.strip():
        b = busca.strip().lower()
        v = v[v["Ticker"].str.lower().str.contains(b) | v["Nombre"].str.lower().str.contains(b)]
    orden = st.selectbox("Ordenar por", ["Upside_prom_%", "Analistas", "Upside_min_%", "Upside_max_%", "Dispersion_%", "MarketCap", "Ticker"])
    v = v.sort_values(orden, ascending=(orden == "Ticker"), na_position="last")
    cols = ["Ticker", "Nombre", "Sector", "Precio", "Min", "Prom", "Mediana", "Max", "Analistas", "Recomendacion",
            "Upside_min_%", "Upside_prom_%", "Upside_max_%", "Dispersion_%"]
    st.subheader("Resultados (%d)" % len(v))
    if len(v) == 0:
        sin = int((df["Cobertura"] != "Sí").sum())
        st.warning("0 resultados. Consultados: %d, sin objetivo de analistas: %d, con error: %d. Si casi todos están 'sin datos' o con error, "
                   "Yahoo está bloqueando: bajá las consultas en paralelo a 1-2, usá lotes de 20-50 y actualizá yfinance (>=0.2.58). "
                   "También probá bajar el mínimo de analistas a 0." % (len(df), sin, len(S.err)))
    st.dataframe(v[cols].reset_index(drop=True), use_container_width=True, height=520,
                 column_config={"Precio": st.column_config.NumberColumn(format="%.2f"), "Min": st.column_config.NumberColumn("Mínimo", format="%.2f"),
                                "Prom": st.column_config.NumberColumn("Promedio", format="%.2f"), "Mediana": st.column_config.NumberColumn(format="%.2f"),
                                "Max": st.column_config.NumberColumn("Máximo", format="%.2f")})
    st.download_button("⬇️ Bajar CSV", v[cols].to_csv(index=False).encode("utf-8"), "proyecciones_analistas.csv", "text/csv")
    st.caption("Upside = objetivo / precio actual - 1. Dispersión = (máx - mín) / promedio: cuanto más alta, más desacuerdo entre analistas. "
               "Con pocos analistas el promedio es poco confiable (por eso el filtro de mínimo).")
    if len(v):
        sel = st.selectbox("Ver rango de un ticker", list(v["Ticker"]))
        r = v[v["Ticker"] == sel].iloc[0]
        if r["Min"] and r["Max"]:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(8, 1.9))
            ax.hlines(0, r["Min"], r["Max"], color="#2962ff", lw=6)
            ax.scatter([r["Prom"]], [0], color="#ff9f43", s=120, zorder=3, label="Promedio %.2f" % r["Prom"])
            ax.axvline(r["Precio"], color="#00c896", lw=2, label="Precio %.2f" % r["Precio"])
            ax.set_yticks([])
            ax.set_title("%s · mín %.2f · máx %.2f · %s analistas" % (sel, r["Min"], r["Max"], int(r["Analistas"]) if r["Analistas"] else "?"), fontsize=10)
            ax.legend(loc="upper center", ncol=2, fontsize=8, frameon=False, bbox_to_anchor=(0.5, -0.25))
            fig.tight_layout()
            st.pyplot(fig)
    if S.err:
        with st.expander("Tickers con error (%d)" % len(S.err)):
            st.dataframe(pd.DataFrame(sorted(S.err.items()), columns=["Ticker", "Error"]), use_container_width=True)


if __name__ == "__main__":
    main()
