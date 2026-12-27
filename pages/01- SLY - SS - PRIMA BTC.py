"""
SLY | PRIMA DE COINBASE - UNIVERSO BINANCE (por lotes, velas de 1 día)

Ejecutar:  streamlit run monitor_prima_binance.py
Necesita:  pip install streamlit pandas numpy requests

Regla por defecto: estar en la moneda cuando
  1) la prima de BTC en Coinbase (promedio de 10 días, corregida por USDT) es positiva, y
  2) BTC está sobre su promedio de 200 días.
La señal se calcula con velas cerradas (00:00 UTC) y la operación se simula en la apertura siguiente.
Solo largo, sin apalancar. Solo lee datos públicos: no usa claves ni envía órdenes.
Herramienta de estudio. No es recomendación de inversión.
"""
import io
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
import requests
import streamlit as st

# ─────────────────────────────────────────────
# PARÁMETROS
# ─────────────────────────────────────────────
BINANCE = ["https://api.binance.com", "https://data-api.binance.vision"]
COINBASE = "https://api.exchange.coinbase.com"
INICIO_DATOS = pd.Timestamp("2020-10-01")   # deja margen para el promedio de 200 días
COMISION = 0.001                            # 0,1% en cada compra y en cada venta

CONFIGS = {
    # nombre: (usa prima BTC, usa prima propia, usa tendencia BTC, usa tendencia propia)
    "Prima de BTC + tendencia de BTC":       (True,  False, True,  False),
    "Prima de BTC":                          (True,  False, False, False),
    "Prima de la moneda":                    (False, True,  False, False),
    "Prima de la moneda + su tendencia":     (False, True,  False, True),
    "Las dos primas":                        (True,  True,  False, False),
    "Solo tendencia de la moneda (control)": (False, False, False, True),
}
PERIODOS = {
    "Todo (junio 2021 a hoy)":                   ("2021-06-01", None),
    "Desde los ETF (marzo 2024 a hoy)":          ("2024-03-01", None),
    "Antes de los ETF (junio 2021 a enero 2024)": ("2021-06-01", "2024-01-11"),
}
EXCLUIR_TAGS = {"bStocks", "stablecoin", "tCommodities"}
ESTABLES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "USDE", "USDS", "USD1", "RLUSD", "XUSD", "BFUSD", "RWUSD",
            "EUR", "EURI", "AEUR", "USTC", "PAXG", "XAUT", "KGST", "U", "FRAX"}
CRIPTO_CON_B = {"BNB", "DGB", "TRB", "CKB", "SHIB", "ARB", "BB", "YB", "BOB"}
NOMBRE_SECTOR = {"Layer1_Layer2": "LAYER 1 / 2", "defi": "DEFI", "Meme": "MEMES", "AI": "IA",
                 "Gaming": "JUEGOS", "NFT": "NFT", "RWA": "RWA", "Payments": "PAGOS",
                 "Infrastructure": "INFRAESTRUCTURA", "storage-zone": "ALMACENAMIENTO", "fan_token": "FAN TOKENS"}


# ─────────────────────────────────────────────
# DESCARGA
# ─────────────────────────────────────────────
_hilo = threading.local()


def sesion():
    """Una conexión por hilo: abrirla de nuevo en cada pedido es muy lento en Coinbase."""
    if not hasattr(_hilo, "s"):
        _hilo.s = requests.Session()
    return _hilo.s


def pedir(url, params=None, intentos=5):
    """GET con reintentos. Respeta el freno que pide el exchange (429/418)."""
    error = None
    for k in range(intentos):
        try:
            r = sesion().get(url, params=params, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 418):
                time.sleep(min(int(r.headers.get("Retry-After", 5)), 60))
            elif 400 <= r.status_code < 500:
                raise ValueError(f"HTTP {r.status_code}: {r.text[:120]}")
            error = RuntimeError(f"HTTP {r.status_code}")
        except requests.RequestException as e:
            error = e
        time.sleep(0.6 * (k + 1))
    raise error


def binance(ruta, params=None):
    # api.binance.com rechaza servidores de EE.UU. (por ejemplo Streamlit Cloud): se pasa al espejo público y se lo recuerda
    try:
        return pedir(BINANCE[0] + ruta, params, 3)
    except Exception:
        r = pedir(BINANCE[1] + ruta, params, 3)
        BINANCE.reverse()
        return r


def hoy_utc():
    return pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


def velas_binance(base):
    """Velas diarias de BASE/USDT desde INICIO_DATOS. La última fila es el día en curso."""
    ini, filas = int(INICIO_DATOS.timestamp() * 1000), []
    while True:
        r = binance("/api/v3/klines", {"symbol": f"{base}USDT", "interval": "1d", "startTime": ini, "limit": 1000})
        filas += r
        if len(r) < 1000:
            break
        ini = r[-1][0] + 86_400_000
    if not filas:
        raise ValueError("Binance no devolvió velas")
    d = pd.DataFrame([x[:5] for x in filas], columns=["t", "open", "high", "low", "close"]).astype(float)
    d.index = pd.to_datetime(d.pop("t"), unit="ms")
    return d[~d.index.duplicated()].sort_index()


def cierres_coinbase(producto, desde):
    """Cierres diarios de Coinbase (máximo 300 velas por pedido)."""
    filas, a, fin = [], pd.Timestamp(desde), hoy_utc()
    while a <= fin:
        z = min(a + pd.Timedelta(days=298), fin)
        filas += pedir(f"{COINBASE}/products/{producto}/candles",
                       {"granularity": 86400, "start": a.isoformat() + "Z", "end": z.isoformat() + "Z"})
        a = z + pd.Timedelta(days=1)
    s = pd.Series({pd.Timestamp(x[0], unit="s"): float(x[4]) for x in filas}, dtype=float)
    return s.sort_index()


def numero(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def capitalizacion(prod, precio):
    """Capitalización en dólares: precio x monedas en circulación (Binance). Si Binance no la da, CoinGecko."""
    cap = {}
    for b, x in prod.items():
        v = numero(x.get("cs")) * precio.get(b + "USDT", np.nan)
        if v > 0:
            cap[b] = v
    if cap:
        return cap
    for pagina in range(1, 5):
        try:
            r = pedir("https://api.coingecko.com/api/v3/coins/markets",
                      {"vs_currency": "usd", "order": "market_cap_desc", "per_page": 250, "page": pagina}, 2)
        except Exception:
            break
        for x in r:
            b, px, v = x["symbol"].upper(), numero(x.get("current_price")), numero(x.get("market_cap"))
            ref = precio.get(b + "USDT", np.nan)
            # Hay símbolos repetidos: solo se acepta si el precio coincide con el de Binance
            if b not in cap and v > 0 and abs(px / ref - 1) < 0.1:
                cap[b] = v
    return cap


@st.cache_data(ttl=3600, show_spinner=False)
def universo():
    """Pares spot contra USDT en Binance, sin acciones tokenizadas, estables ni commodities."""
    info = binance("/api/v3/exchangeInfo", {"permissions": "SPOT"})["symbols"]
    bases = [x["baseAsset"] for x in info if x["quoteAsset"] == "USDT" and x["status"] == "TRADING"]
    try:
        prod = pedir("https://www.binance.com/bapi/asset/v2/public/asset-service/product/get-products?includeEtf=true")
        prod = {x["b"]: x for x in prod["data"] if x.get("q") == "USDT"}
    except Exception:
        prod = {}
    tags = {b: (x.get("tags") or []) for b, x in prod.items()}
    ticker = binance("/api/v3/ticker/24hr")
    vol = {x["symbol"]: float(x["quoteVolume"]) for x in ticker}
    cap = capitalizacion(prod, {x["symbol"]: float(x["lastPrice"]) for x in ticker if float(x["lastPrice"]) > 0})
    filas, fuera = [], 0
    for b in bases:
        t = tags.get(b)
        accion = b.endswith("B") and b not in CRIPTO_CON_B if t is None else False
        if b in ESTABLES or accion or (t and EXCLUIR_TAGS & set(t)):
            fuera += 1
            continue
        sector = next((NOMBRE_SECTOR[k] for k in (t or []) if k in NOMBRE_SECTOR), "OTROS")
        filas.append({"base": b, "sector": "LÍDERES" if b in ("BTC", "ETH") else sector, "vol": vol.get(b + "USDT", 0.0), "cap": cap.get(b, np.nan)})
    u = pd.DataFrame(filas).sort_values("vol", ascending=False).reset_index(drop=True)
    return u, fuera, bool(tags)


@st.cache_data(ttl=3600, show_spinner=False)
def productos_coinbase():
    return {x["base_currency"] for x in pedir(f"{COINBASE}/products")
            if x["quote_currency"] == "USD" and x["status"] == "online"}


@st.cache_data(ttl=1800, show_spinner=False)
def datos_btc():
    """Todo lo común a todas las monedas: BTC en los dos exchanges y USDT en dólares."""
    return velas_binance("BTC"), cierres_coinbase("BTC-USD", INICIO_DATOS), cierres_coinbase("USDT-USD", "2021-05-01")


def bajar_moneda(base, en_coinbase, historial_propio):
    """Descarga una moneda. No usa nada de Streamlit: corre en hilos."""
    try:
        v = velas_binance(base)
        cb = None
        if en_coinbase:
            corto = hoy_utc() - pd.Timedelta(days=290)
            desde = max(v.index[0], pd.Timestamp("2021-05-01")) if historial_propio else max(v.index[0], corto)
            try:
                cb = cierres_coinbase(f"{base}-USD", desde)
            except Exception:
                cb = None      # sin prima propia, pero la moneda igual se analiza
        return base, {"velas": v, "cb": cb, "cb_largo": historial_propio}, "OK"
    except Exception as e:
        return base, None, f"{type(e).__name__}: {e}"


# ─────────────────────────────────────────────
# CÁLCULO
# ─────────────────────────────────────────────
def cerradas(df):
    """Solo velas terminadas: el día en curso no se usa para la señal."""
    return df[df.index < hoy_utc()]


def prima(cb, bn, usdt):
    """Cuánto más caro (+) o más barato (-) está en Coinbase, en %, corregido por el valor de USDT."""
    return (cb / (bn * usdt) - 1) * 100


def senales_btc(btc, cb_btc, usdt, dias_prima, dias_tend):
    c = cerradas(btc)["close"]
    p = prima(cb_btc.reindex(c.index), c, usdt.reindex(c.index))
    return pd.DataFrame({"prima": p, "prima_m": p.rolling(dias_prima).mean(), "close": c, "media": c.rolling(dias_tend).mean()})


def calcular_senal(cfg, velas, cb, sb, usdt, dias_prima, dias_tend):
    """Devuelve (señal diaria, prima propia promediada, promedio de tendencia propio, aviso)."""
    usa_pb, usa_pp, usa_tb, usa_tp = CONFIGS[cfg]
    c = cerradas(velas)["close"]
    b = sb.reindex(c.index)
    media = c.rolling(dias_tend).mean()
    pm, aviso = pd.Series(np.nan, c.index), "OK"
    if cb is not None and len(cb):
        p = prima(cb.reindex(c.index), c, usdt.reindex(c.index))
        if p.abs().median() > 5:      # mismo código, distinta moneda en cada exchange
            aviso = "El código coincide pero no parece la misma moneda en Coinbase"
        else:
            pm = p.rolling(dias_prima).mean()
    ok = pd.Series(True, c.index)
    s = pd.Series(True, c.index)
    if usa_pb: s &= b["prima_m"] > 0;        ok &= b["prima_m"].notna()
    if usa_tb: s &= b["close"] > b["media"]; ok &= b["media"].notna()
    if usa_pp: s &= pm > 0;                  ok &= pm.notna()
    if usa_tp: s &= c > media;               ok &= media.notna()
    if usa_pp and not ok.any() and aviso == "OK":
        aviso = "Sin par en dólares en Coinbase: no se puede calcular su prima"
    if usa_tp and media.notna().sum() == 0:
        aviso = f"Historial insuficiente: {len(c)} velas (se necesitan {dias_tend})"
    return (s & ok), ok, pm, media, aviso


def backtest(velas, senal, ok, desde, hasta):
    """Señal al cierre del día i, operación en la apertura del día i+1. Todo el capital, sin apalancar."""
    d = velas
    if d.index[-1] < hoy_utc():      # todavía no existe la vela de hoy
        u = d["close"].iloc[-1]
        d = pd.concat([d, pd.DataFrame({"open": u, "high": u, "low": u, "close": u}, index=[hoy_utc()])])
    o, c, idx = d["open"].values, d["close"].values, d.index
    n = len(d)
    rango = (idx >= pd.Timestamp(desde)) & ((idx < pd.Timestamp(hasta)) if hasta else True)
    s = senal.reindex(idx).fillna(False).values.astype(bool) & rango
    valido = ok.reindex(idx).fillna(False).values.astype(bool) & rango
    if not valido[:n - 1].any():
        return None
    i0 = int(np.argmax(valido))
    ult = n - 1 if hasta is None else int(np.max(np.where(rango)[0]))
    cap, ent, k_ent, curva, ops = 1.0, None, None, [1.0], []
    o, c, s = o.tolist(), c.tolist(), s.tolist()      # listas: el bucle es mucho más rápido
    for i in range(i0, n - 1):
        if ent is None and s[i]:
            ent, k_ent = o[i + 1], i + 1
            cap *= 1 - COMISION
        elif ent is not None and not s[i]:
            cap *= o[i + 1] / ent * (1 - COMISION)
            ops.append((idx[k_ent], idx[i + 1], ent, o[i + 1] / ent * (1 - COMISION) ** 2 - 1))
            ent = None
        if i + 1 <= ult + 1:
            curva.append(cap if ent is None else cap * c[i + 1] / ent)
        if i > ult:
            break
    curva = np.array(curva)
    c = d["close"].values
    mant = c[i0:ult + 1] / c[i0]
    # Última operación: la que sigue abierta o, si no hay, la última cerrada
    if ent is not None:
        ult_op = (idx[k_ent], None, ent, c[-1] / ent * (1 - COMISION) - 1)
    else:
        ult_op = ops[-1] if ops else None
    # Lo más abajo que llegó el precio respecto de la compra (mínimos diarios), antes de salir
    ult_caida = np.nan
    if ult_op:
        sale = ult_op[1]
        minimo = d["low"][(idx >= ult_op[0]) & ((idx < sale) if sale is not None else True)].min()
        if sale is not None:
            minimo = min(minimo, d["open"].loc[sale])      # la salida se hace en la apertura de ese día
        ult_caida = (minimo / ult_op[2] - 1) * 100
    return {
        "resultado": (curva[-1] - 1) * 100, "caida": (curva / np.maximum.accumulate(curva) - 1).min() * 100,
        "mantener": (mant[-1] - 1) * 100, "caida_mant": (mant / np.maximum.accumulate(mant) - 1).min() * 100,
        "ops": len(ops), "ganadas": sum(r > 0 for *_, r in ops), "dias": ult - i0,
        "ultima": ult_op, "ultima_caida": ult_caida,
    }


def analizar(datos, uni, cfg, periodo, dias_prima, dias_tend, btc, cb_btc, usdt):
    sb = senales_btc(btc, cb_btc, usdt, dias_prima, dias_tend)
    desde, hasta = PERIODOS[periodo]
    info = uni.set_index("base")
    filas = []
    for base, (d, motivo) in datos.items():
        f = {"Activo": base, "Sector": info["sector"].get(base, "OTROS"), "Vol 24h (M USDT)": info["vol"].get(base, np.nan) / 1e6,
             "Cap. mercado (M USD)": info["cap"].get(base, np.nan) / 1e6}
        if d is None:
            filas.append({**f, "Estado": "SIN CÁLCULO", "Motivo": motivo})
            continue
        s, ok, pm, media, aviso = calcular_senal(cfg, d["velas"], d["cb"], sb, usdt, dias_prima, dias_tend)
        c = cerradas(d["velas"])["close"]
        if len(c) < 2 or not ok.any():
            filas.append({**f, "Estado": "SIN CÁLCULO", "Motivo": aviso if aviso != "OK" else "Historial insuficiente"})
            continue
        hoy, ayer = bool(s.iloc[-1]), bool(s.iloc[-2])
        estado = ("COMPRA NUEVA" if not ayer else "DENTRO") if hoy else ("SALIDA NUEVA" if ayer else "AFUERA")
        actual = backtest(d["velas"], s, ok, "2021-06-01", None)      # estado de hoy, sin depender del período elegido
        op = actual["ultima"] if actual else None
        r = backtest(d["velas"], s, ok, desde, hasta)
        f.update({
            "Estado": estado, "Precio": d["velas"]["close"].iloc[-1],
            "Última compra": op[0] if op else None, "Última salida": op[1] if op else None,
            "Última operación %": op[3] * 100 if op else np.nan,
            "Máx. caída en la operación %": actual["ultima_caida"] if op else np.nan,
            "Desde esa compra a hoy %": (d["velas"]["close"].iloc[-1] / op[2] - 1) * 100 if op else np.nan,
            "Prima moneda %": pm.iloc[-1],
            "vs media %": (c.iloc[-1] / media.iloc[-1] - 1) * 100 if media.notna().iloc[-1] else np.nan,
        })
        if r:
            f.update({"Estrategia %": r["resultado"], "Mantener %": r["mantener"], "Peor caída %": r["caida"],
                      "Caída mantener %": r["caida_mant"], "Operaciones": r["ops"],
                      "Ganadas %": r["ganadas"] / r["ops"] * 100 if r["ops"] else np.nan, "Días probados": r["dias"]})
        else:
            aviso = "Sin datos en el período elegido"
        f["Motivo"] = "Poco historial: menos de 1 año" if aviso == "OK" and r and r["dias"] < 365 else aviso
        filas.append(f)
    cols = ["Activo", "Cap. mercado (M USD)", "Sector", "Estado", "Última compra", "Última salida", "Última operación %", "Máx. caída en la operación %", "Desde esa compra a hoy %", "Precio", "Prima moneda %", "vs media %",
            "Estrategia %", "Mantener %", "Peor caída %", "Caída mantener %", "Operaciones", "Ganadas %", "Días probados",
            "Vol 24h (M USDT)", "Motivo"]
    return pd.DataFrame(filas).reindex(columns=cols), sb


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
CSS = """<style>
h1 { color:#E65100; font-weight:800; border-bottom:3px solid #E65100; }
.stProgress > div > div > div > div { background-color:#E65100; }
.caja { background:#FFF3E0; padding:12px 15px; border-radius:8px; border-left:5px solid #E64A19; margin-bottom:10px; color:#1C1E21; }
.caja b { color:#BF360C; }
/* Se oculta la descarga CSV propia de Streamlit: usa punto decimal y el Excel en español la lee mal */
[data-testid="stElementToolbarButton"]:has(button[aria-label="Download as CSV"]), button[aria-label="Download as CSV"] { display:none !important; }
</style>"""
VERDE, ROJO, AMARILLO = "background-color:#C8E6C9;color:#1B5E20;font-weight:bold", "background-color:#FFCDD2;color:#B71C1C;font-weight:bold", "background-color:#FFF9C4;color:#827717;font-weight:bold"


def color_estado(v):
    return {"COMPRA NUEVA": VERDE, "DENTRO": VERDE, "SALIDA NUEVA": AMARILLO, "AFUERA": ROJO}.get(v, "")


def a_excel(v):
    """Archivo .xlsx con números y fechas reales, armado sin instalar ninguna librería extra."""
    # Estilos: 0 general, 1 título en negrita, 2 fecha, 3 tres decimales, 4 miles con un decimal, 5 entero
    def estilo_col(col):
        if col in ("Última compra", "Última salida"):
            return 2
        if col == "Prima moneda %":
            return 3
        if col in ("Operaciones", "Días probados"):
            return 5
        return 4 if col.endswith("%") or col in ("Cap. mercado (M USD)", "Vol 24h (M USDT)") else 0

    def letra(n):
        t = ""
        while n:
            n, r = divmod(n - 1, 26)
            t = chr(65 + r) + t
        return t

    def celda(ref, x, est):
        if x is None or pd.isna(x):
            return ""
        if est == 2:
            return f'<c r="{ref}" s="2"><v>{(pd.Timestamp(x) - pd.Timestamp("1899-12-30")).days}</v></c>'
        if isinstance(x, str):
            return f'<c r="{ref}" s="{est}" t="inlineStr"><is><t>{escape(x)}</t></is></c>'
        x = float(x)
        if not np.isfinite(x):
            return ""
        x = round(x, {3: 3, 4: 1, 5: 0}.get(est, 12))
        return f'<c r="{ref}" s="{est}"><v>{x!r}</v></c>'

    cols = list(v.columns)
    letras, estilos = [letra(n) for n in range(1, len(cols) + 1)], [estilo_col(c) for c in cols]
    filas = ['<row r="1">' + "".join(celda(f"{a}1", c, 1) for a, c in zip(letras, cols)) + "</row>"]
    for n, fila in enumerate(v.itertuples(index=False, name=None), 2):
        filas.append(f'<row r="{n}">' + "".join(celda(f"{a}{n}", x, e) for a, x, e in zip(letras, fila, estilos)) + "</row>")
    anchos = "".join(f'<col min="{n}" max="{n}" width="{max(12, len(c) + 4)}" customWidth="1"/>' for n, c in enumerate(cols, 1))
    cab = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    paq = "http://schemas.openxmlformats.org/package/2006"
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    partes = {
        "[Content_Types].xml": f'<Types xmlns="{paq}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{tipo}.sheet.main+xml"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{tipo}.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="{tipo}.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{paq}/relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Prima Binance" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{paq}/relationships"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet xmlns="{ns}"><numFmts count="3"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="165" formatCode="0.000"/>'
            '<numFmt numFmtId="166" formatCode="#,##0.0"/></numFmts>'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="6">'
            + "".join(f'<xf numFmtId="{f}" fontId="{b}" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'
                      for f, b in ((0, 0), (0, 1), (164, 0), (165, 0), (166, 0), (1, 0)))
            + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/>'
            f'</sheetView></sheetViews><cols>{anchos}</cols><sheetData>{"".join(filas)}</sheetData><autoFilter ref="A1:{letras[-1]}{len(v) + 1}"/></worksheet>',
    }
    # Excel exige una ventana declarada para poder fijar la primera fila
    partes["xl/workbook.xml"] = partes["xl/workbook.xml"].replace("<sheets>", "<bookViews><workbookView/></bookViews><sheets>")
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, texto in partes.items():
            z.writestr(nombre, cab + texto)
    return salida.getvalue()


def color_num(v):
    return "" if pd.isna(v) else ("color:#2E9E44" if v > 0 else "color:#E5484D")   # se leen en tema claro y oscuro


def descargar(bases, historial_propio, en_cb):
    """Baja las monedas que falten y las acumula en memoria."""
    mem = st.session_state["datos"]
    falta = []
    for b in bases:
        d = mem.get(b, (None, ""))[0]
        if d is None or (historial_propio and b in en_cb and not d["cb_largo"]):
            falta.append(b)
    if not falta:
        return 0
    barra = st.progress(0.0, text="Descargando...")
    with ThreadPoolExecutor(5) as ex:
        tareas = ex.map(lambda b: bajar_moneda(b, b in en_cb, historial_propio), falta)
        for i, (b, d, motivo) in enumerate(tareas):
            mem[b] = (d, motivo)
            barra.progress((i + 1) / len(falta), text=f"{i + 1} de {len(falta)}: {b}")
    barra.empty()
    st.session_state["hora"] = pd.Timestamp.now(tz="UTC")
    return len(falta)


def main():
    st.set_page_config(layout="wide", page_title="SLY | PRIMA DE COINBASE - BINANCE")
    st.markdown(CSS, unsafe_allow_html=True)
    st.session_state.setdefault("datos", {})
    st.title("SLY | PRIMA DE COINBASE - UNIVERSO BINANCE")

    try:
        with st.spinner("Leyendo Binance y Coinbase..."):
            uni, fuera, con_tags = universo()
            en_cb = productos_coinbase()
            btc, cb_btc, usdt = datos_btc()
    except Exception as e:
        st.error(f"No pude leer los datos generales: {type(e).__name__}: {e}")
        st.stop()

    with st.sidebar:
        st.header("Configuración")
        cfg = st.selectbox("Estrategia", list(CONFIGS), index=0)
        periodo = st.selectbox("Período a probar", list(PERIODOS), index=0)
        orden = st.selectbox("Ordenar por", ["Capitalización de mercado", "Volumen en 24 h"], index=0)
        por_cap = orden == "Capitalización de mercado"
        with st.expander("Ajustes"):
            dias_prima = st.number_input("Días de promedio de la prima", 1, 100, 10)
            dias_tend = st.number_input("Días del promedio de tendencia", 20, 400, 200)
            vol_min = st.number_input("Volumen mínimo en 24 h (millones de USDT)", 0.0, 1000.0, 0.0, 0.5)
        lista = uni[uni["vol"] >= vol_min * 1e6].sort_values(["cap", "vol"] if por_cap else ["vol"], ascending=False)["base"].tolist()
        st.caption(f"{len(lista)} criptomonedas, de mayor a menor {'capitalización' if por_cap else 'volumen'}. Quedaron afuera {fuera} pares: acciones tokenizadas, estables y commodities.")
        if por_cap and uni["cap"].isna().all():
            st.warning("No pude leer la capitalización de mercado: se ordena por volumen.")
        if not con_tags:
            st.warning("Binance no devolvió las etiquetas: el filtro de acciones se hizo por nombre y puede fallar en alguna.")

        st.header("Lotes")
        tam = st.number_input("Tamaño de lote", 10, 100, 50, 10)
        lotes = [lista[i:i + tam] for i in range(0, len(lista), tam)] or [[]]
        mem = st.session_state["datos"]

        def nombre_lote(i):
            hechas = sum(b in mem for b in lotes[i])
            return f"Lote {i + 1}: {lotes[i][0] if lotes[i] else '-'} ... ({hechas}/{len(lotes[i])})"
        k = st.selectbox("Lote", range(len(lotes)), format_func=nombre_lote)
        propia = CONFIGS[cfg][1]
        uno = st.button("ANALIZAR LOTE Y ACUMULAR", type="primary", use_container_width=True)
        todos = st.button("Analizar todos los lotes", use_container_width=True)
        st.caption("Todos los lotes juntos tardan unos 2 a 4 minutos.")
        if st.button("Vaciar resultados y volver a bajar", use_container_width=True):
            st.session_state["datos"] = {}
            datos_btc.clear()
            universo.clear()
            st.rerun()

    if uno or todos:
        descargar(lista if todos else lotes[k], propia, en_cb)
        st.rerun()

    # Se recalcula solo si cambian los datos o la configuración, no con cada filtro de la tabla
    clave = ("v4", cfg, periodo, dias_prima, dias_tend, len(st.session_state["datos"]), str(st.session_state.get("hora")), str(hoy_utc()), btc["close"].iloc[-1])
    if st.session_state.get("clave") != clave:
        with st.spinner("Calculando..."):
            st.session_state["tabla"] = analizar(st.session_state["datos"], uni, cfg, periodo, dias_prima, dias_tend, btc, cb_btc, usdt)
        st.session_state["clave"] = clave
    tabla, sb = st.session_state["tabla"]
    u = sb.iloc[-1]

    # ---- Estado general: es común a todas las monedas
    a, b, c, d = st.columns(4)
    a.metric("BTC (último cierre)", f"{u['close']:,.0f}")
    b.metric(f"Prima de BTC ({dias_prima} días)", f"{u['prima_m']:+.4f}%", "positiva" if u["prima_m"] > 0 else "- negativa")
    c.metric(f"BTC vs promedio {dias_tend} días", f"{(u['close'] / u['media'] - 1) * 100:+.1f}%", "arriba" if u["close"] > u["media"] else "- abajo")
    general = u["prima_m"] > 0 and u["close"] > u["media"]
    d.metric("Prima de BTC + tendencia de BTC", "POSITIVA" if general else "NEGATIVA")
    st.caption(f"Señal con velas cerradas hasta el {sb.index[-1]:%d/%m/%Y} (00:00 UTC). Se recalcula una vez por día.")
    if not (CONFIGS[cfg][1] or CONFIGS[cfg][3]):
        st.info("Esta estrategia depende solo de BTC: la señal cambia el mismo día en todas las monedas. Lo que distingue a cada una es cómo le fue, su caída, su volumen y su propia prima.")

    if tabla.empty:
        st.markdown('<div class="caja"><b>Para empezar:</b> elegí un lote en la barra izquierda y tocá ANALIZAR LOTE Y ACUMULAR. Los resultados de cada lote se van sumando.</div>', unsafe_allow_html=True)
        st.stop()

    # ---- Resumen de lo acumulado
    ok = tabla[tabla["Estrategia %"].notna()]
    st.subheader(f"Resumen: {len(tabla)} de {len(lista)} monedas analizadas")
    if len(ok):
        x = st.columns(5)
        x[0].metric("Moneda del medio: estrategia", f"{ok['Estrategia %'].median():+.0f}%")
        x[1].metric("Moneda del medio: mantener", f"{ok['Mantener %'].median():+.0f}%")
        x[2].metric("Terminaron en ganancia", f"{(ok['Estrategia %'] > 0).sum()} de {len(ok)}")
        x[3].metric("Le ganaron a mantener", f"{(ok['Estrategia %'] > ok['Mantener %']).sum()} de {len(ok)}")
        x[4].metric("Peor caída del medio", f"{ok['Peor caída %'].median():.0f}%")

    con_op = tabla[tabla["Última operación %"].notna()]
    if len(con_op):
        ult, sin_salir = con_op["Última operación %"], con_op["Desde esa compra a hoy %"]
        st.markdown("**Última señal de compra de cada moneda**")
        y = st.columns(4)
        y[0].metric("Ganaron en la última operación", f"{(ult > 0).sum()} de {len(ult)}")
        y[1].metric("Última operación: moneda del medio", f"{ult.median():+.1f}%")
        y[2].metric("Sin salir, desde esa compra a hoy", f"{sin_salir.median():+.1f}%")
        baja = con_op["Máx. caída en la operación %"]
        y[3].metric("Cayeron 20% o más antes de salir", f"{(baja <= -20).sum()} de {len(baja)}")
        st.caption("Última operación: lo ganado o perdido entre la compra y la salida, con comisiones. Si sigue abierta, hasta ahora. No depende del período elegido. "
                   "Máxima caída: lo más abajo que llegó el precio respecto de la compra, antes de salir. Con 5x, una caída cercana al 20% liquida la posición.")

    activas = tabla[tabla["Estado"].isin(["COMPRA NUEVA", "DENTRO"])]
    if len(activas):
        st.subheader(f"Con señal activa: {len(activas)}")
        cols = st.columns(3)
        for i, (sec, g) in enumerate(activas.groupby("Sector")["Activo"]):
            cols[i % 3].markdown(f'<div class="caja"><b>{sec}: {len(g)}</b><br><small>{", ".join(g)}</small></div>', unsafe_allow_html=True)
    else:
        st.warning("Hoy no hay ninguna moneda con señal activa en lo analizado.")

    # ---- Matriz
    st.subheader("Matriz de señales")
    f1, f2, f3 = st.columns([2, 2, 1])
    est = f1.multiselect("Estado", sorted(tabla["Estado"].unique()))
    sec = f2.multiselect("Sector", sorted(tabla["Sector"].unique()))
    un_anio = f3.checkbox("Solo con 1 año o más de historial", value=False)
    v = tabla
    if est: v = v[v["Estado"].isin(est)]
    if sec: v = v[v["Sector"].isin(sec)]
    if un_anio: v = v[v["Días probados"] >= 365]
    v = v.sort_values(["Cap. mercado (M USD)", "Vol 24h (M USDT)"] if por_cap else ["Vol 24h (M USDT)"], ascending=False).reset_index(drop=True)
    pct = ["Última operación %", "Máx. caída en la operación %", "Desde esa compra a hoy %", "vs media %", "Estrategia %", "Mantener %", "Peor caída %", "Caída mantener %", "Ganadas %"]
    estilo = (v.style.map(color_estado, subset=["Estado"])
              .map(color_num, subset=["Última operación %", "Máx. caída en la operación %", "Desde esa compra a hoy %", "Prima moneda %", "vs media %", "Estrategia %", "Mantener %"])
              .format({**{p: "{:.1f}" for p in pct}, "Prima moneda %": "{:+.3f}", "Vol 24h (M USDT)": "{:,.1f}", "Cap. mercado (M USD)": "{:,.0f}", "Precio": "{:.6g}",
                       "Operaciones": "{:.0f}", "Días probados": "{:.0f}", "Última compra": "{:%d/%m/%Y}", "Última salida": "{:%d/%m/%Y}"}, na_rep="-"))
    st.download_button("Descargar Excel", a_excel(v), "prima_binance.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    st.dataframe(estilo, use_container_width=True, height=600, hide_index=True)
    if st.session_state.get("hora") is not None:
        st.caption(f"Última descarga: {st.session_state['hora']:%d/%m/%Y %H:%M} UTC. Los precios no se actualizan solos.")
    st.caption("Simulación sin apalancar, con 0,1% de comisión por compra y por venta. Solo incluye monedas que hoy siguen cotizando, y eso mejora los resultados. No es recomendación de inversión.")


if __name__ == "__main__":
    main()
