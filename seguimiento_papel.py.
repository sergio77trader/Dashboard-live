# -*- coding: utf-8 -*-
"""
SLY | SEGUIMIENTO EN PAPEL
Sigue cuatro reglas fijas desde el 1/1/2027, sin operar. No es recomendación de inversión.

    streamlit run seguimiento_papel.py

Para verla como una pestaña al lado del monitor: poner este archivo y flujos_eth.csv dentro de una carpeta "pages".

Las reglas y la fecha de inicio NO se cambian: si se tocan, el seguimiento deja de servir como prueba.
Todo se recalcula desde la fecha de inicio cada vez que se abre, así que no hace falta guardar resultados.
"""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st

# ─────────────────────────────────────────────
# REGLAS FIJAS (no tocar)
# ─────────────────────────────────────────────
INICIO = pd.Timestamp("2027-01-01")   # primera apertura operada, 00:00 UTC
DIAS_FLUJO = 20                       # ruedas que se suman
ESPERA_FLUJO = 2                      # el flujo del día D se usa en la apertura de D+2
CANALES = (5, 10, 20, 30, 60, 90, 150, 250, 360)
VOL_OBJETIVO, DIAS_VOL = 0.50, 60
DIAS_MAXIMO, CANT_MONEDAS, DIAS_VOLUMEN, EDAD_MINIMA = 50, 20, 30, 120

R_BTC, R_ETH, R_TEND, R_MAX = "Flujos ETF de BTC", "Flujos ETF de ETH", "Tendencia de BTC", "Máximos de 50 días"
HISTORIA = pd.DataFrame([
    [R_BTC, "2024-2026", 34, -36, "17 entradas. Con sumas de 40 días o más no gana"],
    [R_ETH, "8/2024-12/2026", 23, -47, "14 entradas. Sin sus 3 mejores meses pierde"],
    [R_TEND, "2019-2026", 28, -39, "Perdió 8% anual en 2025-26"],
    [R_MAX, "2019-2026", 10, -20, "Cerca de 10% anual. Necesita 20 posiciones"],
], columns=["Regla", "Período simulado", "Por año %", "Caída máxima %", "A tener en cuenta"])

BINANCE = ["https://data-api.binance.vision", "https://api.binance.com"]
URL_FLUJOS_BTC = "https://www.tftc.io/bitcoin-etf-flows/data.json"
PAGINA_ETH = "https://www.coinglass.com/etf/ethereum"
ARCHIVO_ETH = Path(__file__).resolve().parent / "flujos_eth.csv"
ESTABLES = set("USDC FDUSD TUSD USDP DAI USDE USDS USD1 RLUSD XUSD BFUSD RWUSD EUR EURI AEUR USTC PAXG XAUT KGST U FRAX BUSD PAX "
               "USDSB SUSD GBP AUD UST WBTC WBETH BNSOL BTCB BKRW".split())
EXCLUIR_TAGS = {"bStocks", "stablecoin", "tCommodities"}

# ─────────────────────────────────────────────
# DATOS
# ─────────────────────────────────────────────
_local = threading.local()


def pedir(url, params=None, intentos=4):
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers["User-Agent"] = "seguimiento-papel"
    error = None
    for k in range(intentos):
        try:
            r = _local.s.get(url, params=params, timeout=30)
            if r.status_code == 200:
                return r.json()
            error = f"código {r.status_code}"
            if r.status_code in (418, 429):
                time.sleep(min(int(r.headers.get("Retry-After", 20)), 60))
                continue
            if 400 <= r.status_code < 500:
                break
        except (requests.RequestException, ValueError) as e:
            error = type(e).__name__
        time.sleep(1 + k)
    raise RuntimeError(f"{url.split('/')[2]}: {error}")


def binance(ruta, params=None):
    for n, base in enumerate(BINANCE):
        try:
            return pedir(base + ruta, params)
        except RuntimeError:
            if n == len(BINANCE) - 1:
                raise


def velas(base, desde):
    t, filas = int(desde.timestamp() * 1000), []
    while True:
        r = binance("/api/v3/klines", dict(symbol=base + "USDT", interval="1d", startTime=t, limit=1000))
        filas += r
        if len(r) < 1000:
            break
        t = r[-1][0] + 1
    d = pd.DataFrame([[x[0], float(x[1]), float(x[4]), float(x[7])] for x in filas], columns=["t", "o", "c", "q"])
    d.index = pd.to_datetime(d.pop("t"), unit="ms")
    return d


@st.cache_data(ttl=1800, show_spinner="Bajando BTC y ETH…")
def datos_principales():
    return velas("BTC", pd.Timestamp("2019-01-01")), velas("ETH", INICIO - pd.Timedelta(days=10))


@st.cache_data(ttl=1800, show_spinner="Bajando flujos de los ETF de BTC…")
def flujos_btc():
    j = pedir(URL_FLUJOS_BTC)
    dias = next(v for v in j.values() if isinstance(v, list) and v and isinstance(v[0], dict) and "netFlowUsd" in v[0])
    s = pd.Series({pd.Timestamp(d["date"]): d["netFlowUsd"] for d in dias}, dtype=float).dropna().sort_index()
    return s / 1e6


@st.cache_data(ttl=3600, show_spinner="Bajando todas las monedas de Binance (alrededor de un minuto)…")
def datos_universo(desde):
    pares, aviso = binance("/api/v3/exchangeInfo")["symbols"], None
    try:
        prod = pedir("https://www.binance.com/bapi/asset/v2/public/asset-service/product/get-products?includeEtf=true", intentos=2)["data"]
        tags = {x["b"]: set(x.get("tags") or []) for x in prod if x["q"] == "USDT"}
    except (RuntimeError, KeyError, TypeError):
        tags, aviso = {}, "Binance no devolvió las categorías: podría colarse alguna acción o materia prima entre las 20 monedas."
    bases = []
    for x in pares:
        b = x["baseAsset"]
        apalancada = re.search(r"(UP|DOWN|BULL|BEAR)$", b) and b not in ("JUP", "SYRUP", "PUMP", "SUPER")
        if x["quoteAsset"] == "USDT" and b not in ESTABLES and not apalancada and not tags.get(b, set()) & EXCLUIR_TAGS:
            bases.append(b)

    def una(b):
        try:
            return b, velas(b, desde), None
        except RuntimeError as e:
            return b, None, str(e)

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(una, bases))
    return {b: d for b, d, _ in res if d is not None and len(d)}, [b for b, _, e in res if e], aviso


def leer_eth():
    if not ARCHIVO_ETH.exists():
        return pd.DataFrame({"fecha": pd.Series(dtype="datetime64[ns]"), "flujo_miles_eth": pd.Series(dtype=float)})
    d = pd.read_csv(ARCHIVO_ETH, sep=";", decimal=",")
    d["fecha"] = pd.to_datetime(d["fecha"], dayfirst=True)
    return d.sort_values("fecha").reset_index(drop=True)


def eth_a_csv(d):
    d = d.dropna().drop_duplicates("fecha", keep="last").sort_values("fecha")
    return d.assign(fecha=d["fecha"].dt.strftime("%d/%m/%Y")).to_csv(index=False, sep=";", decimal=",")


# ─────────────────────────────────────────────
# REGLAS: cada una devuelve qué parte del capital está invertida en cada día (desde la apertura de ese día)
# ─────────────────────────────────────────────
def posicion_flujos(flujos, dias):
    senal = (flujos.rolling(DIAS_FLUJO).sum() > 0).astype(float)
    todos = pd.date_range(min(senal.index[0], dias[0]), dias[-1])
    return senal.reindex(todos).ffill().shift(ESPERA_FLUJO).fillna(0).reindex(dias)


def canales_a_favor(cierre):
    total, v = np.zeros(len(cierre)), cierre.values
    for n in CANALES:
        alto, bajo = cierre.rolling(n).max().values, cierre.rolling(n).min().values
        dentro, piso = False, 0.0
        for i in range(len(v)):
            if np.isnan(alto[i]):
                continue
            medio = (alto[i] + bajo[i]) / 2
            if dentro:
                if v[i] < piso:
                    dentro = False
                else:
                    piso = max(piso, medio)
            elif v[i] >= alto[i]:
                dentro, piso = True, medio
            total[i] += dentro
    return pd.Series(total, cierre.index)


def posicion_tendencia(cierre, dias):
    vol = cierre.pct_change().rolling(DIAS_VOL).std() * 365 ** 0.5
    w = canales_a_favor(cierre) / len(CANALES) * np.minimum(1, VOL_OBJETIVO / vol)
    return w.reindex(pd.date_range(w.index[0], dias[-1])).shift(1).reindex(dias).fillna(0)


def posicion_maximos(cierres, volumen, dias):
    """20 monedas de mayor volumen al primer día de cada mes; 1/20 en cada una que cerró en su máximo de 50 días."""
    orden = volumen.rolling(DIAS_VOLUMEN, min_periods=DIAS_VOLUMEN).median()
    orden = orden.where((cierres.notna().cumsum() >= EDAD_MINIMA) & cierres.notna())
    orden = orden[orden.index.day == 1].rank(axis=1, ascending=False).reindex(cierres.index, method="ffill")
    en_maximo = (cierres >= cierres.rolling(DIAS_MAXIMO).max()) & cierres.notna()
    w = (en_maximo & (orden <= CANT_MONEDAS)).astype(float) / CANT_MONEDAS
    return w.reindex(pd.date_range(w.index[0], dias[-1])).shift(1).reindex(dias).fillna(0), orden.iloc[-1]


def retornos(aperturas, cierres, dias):
    """De apertura a apertura; el día en curso (o el último de una moneda retirada) va hasta el último precio."""
    salida = aperturas.shift(-1)
    return (salida.where(salida.notna(), cierres) / aperturas - 1).reindex(dias).fillna(0)


def resultado(w, r, costo):
    """w y r: tablas día x moneda. Devuelve el rendimiento diario con costos sobre cada cambio de posición."""
    cambio = w.diff().abs()
    cambio.iloc[0] = w.iloc[0].abs()
    return (w * r).sum(axis=1) - cambio.sum(axis=1) * costo


def operaciones(regla, w, aperturas, cierres, costo):
    filas = []
    for m in w.columns:
        pos = w[m].values > 0
        i = 0
        while i < len(pos):
            if not pos[i]:
                i += 1
                continue
            j = i
            while j < len(pos) and pos[j]:
                j += 1
            compra = aperturas[m].get(w.index[i], np.nan)
            cerrada = j < len(pos)
            venta = aperturas[m].get(w.index[j], np.nan) if cerrada else np.nan
            if pd.isna(venta):
                venta = cierres[m].loc[:w.index[min(j, len(pos) - 1)]].dropna().iloc[-1]
            neto = venta / compra * (1 - costo) ** (2 if cerrada else 1) - 1
            filas.append([regla, m, w.index[i], w.index[j] if cerrada else pd.NaT, "Cerrada" if cerrada else "Abierta", neto * 100])
            i = j
    return filas


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
CSS = """<style>
h1 { color:#E65100; font-weight:800; border-bottom:3px solid #E65100; }
.caja { background:#FFF3E0; padding:12px 15px; border-radius:8px; border-left:5px solid #E64A19; margin-bottom:10px; color:#1C1E21; }
[data-testid="stElementToolbarButton"]:has(button[aria-label="Download as CSV"]), button[aria-label="Download as CSV"] { display:none !important; }
</style>"""


def accion(hoy, ayer, momento):
    if momento == "antes":
        return "DENTRO" if hoy > 0 else "AFUERA"
    if momento == "primer día":   # el papel arranca sin posición
        ayer = 0
    if hoy > 0:
        return "MANTENER" if ayer > 0 else "COMPRAR"
    return "VENDER" if ayer > 0 else "AFUERA"


def color_accion(v):
    return {"COMPRAR": "background-color:#C8E6C9;color:#1B5E20;font-weight:bold", "MANTENER": "background-color:#C8E6C9;color:#1B5E20",
            "DENTRO": "background-color:#C8E6C9;color:#1B5E20",
            "VENDER": "background-color:#FFF9C4;color:#827717;font-weight:bold", "AFUERA": "background-color:#FFCDD2;color:#B71C1C"}.get(v, "")


def editor_eth():
    with st.expander("✏️ Cargar flujos de los ETF de ETH (una vez por semana alcanza)"):
        st.markdown(f"Abrí [CoinGlass]({PAGINA_ETH}), mirá la columna **Total** en ETH y agregá abajo una fila por cada día que falte. "
                    "Van en **miles de ETH**: `+14.25K` se carga como 14,25 y `-6.15K` como -6,15. Los días con +0 también se cargan. "
                    "CoinGlass muestra solo los últimos 10 días.")
        d = st.data_editor(leer_eth().iloc[::-1].reset_index(drop=True), num_rows="dynamic", use_container_width=True, height=280, key="eth",
                           column_config={"fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY", required=True),
                                          "flujo_miles_eth": st.column_config.NumberColumn("Flujo (miles de ETH)", format="%.2f", required=True)})
        d["fecha"] = pd.to_datetime(d["fecha"])
        a, b = st.columns(2)
        if a.button("Guardar en esta computadora", use_container_width=True):
            ARCHIVO_ETH.write_text(eth_a_csv(d), encoding="utf-8")
            st.success("Guardado en flujos_eth.csv")
        b.download_button("Descargar flujos_eth.csv", eth_a_csv(d), "flujos_eth.csv", "text/csv", use_container_width=True)
        st.caption("En Streamlit Cloud lo guardado se pierde al reiniciar: descargá el archivo y reemplazalo en GitHub.")
    d = d.dropna().drop_duplicates("fecha", keep="last").sort_values("fecha")
    return d.set_index("fecha")["flujo_miles_eth"].astype(float)


def main():
    st.set_page_config(layout="wide", page_title="SLY | SEGUIMIENTO EN PAPEL")
    st.markdown(CSS, unsafe_allow_html=True)
    st.title("Seguimiento en papel")
    hoy = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    empezo = hoy >= INICIO
    momento = "antes" if not empezo else ("primer día" if hoy == INICIO else "en curso")
    st.markdown(f'<div class="caja">Cuatro reglas fijas, seguidas desde el <b>{INICIO:%d/%m/%Y}</b> sin plata real. '
                "Los días cambian a las 21:00 de Argentina (00:00 UTC). No es recomendación de inversión.</div>", unsafe_allow_html=True)
    with st.sidebar:
        capital = st.number_input("Capital por regla (US$)", 10.0, 1e6, 50.0, step=10.0)
        costo = st.number_input("Costo por operación, compra o venta (%)", 0.0, 2.0, 0.15, step=0.05) / 100
        con_max = st.checkbox("Incluir máximos de 50 días", True, help="Baja todas las monedas de Binance: la primera vez tarda más.")
        if st.button("Actualizar datos", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    fe = editor_eth()

    try:
        btc, eth = datos_principales()
    except RuntimeError as e:
        st.error(f"No se pudieron bajar los precios de BTC y ETH ({e}). Probá de nuevo en unos minutos.")
        st.stop()
    # Antes del inicio se muestra solo el estado; el día previo permite saber si la posición cambió
    dias = pd.date_range(INICIO, hoy) if empezo else pd.DatetimeIndex([hoy])
    amplio = pd.date_range(dias[0] - pd.Timedelta(days=1), dias[-1])
    cb = btc["c"][btc.index < hoy]   # solo días cerrados
    estado, curvas, ops, avisos = [], {}, [], []

    def sumar(regla, w, ap, ci, dato, detalle, registrar=True):
        total = w.sum(axis=1)
        estado.append([regla, accion(total.iloc[-1], total.iloc[-2], momento), total.iloc[-1] * 100, dato, detalle])
        if empezo:
            wd = w.loc[dias]
            curvas[regla] = (1 + resultado(wd, retornos(ap, ci, dias), costo)).cumprod() * capital
            if registrar:
                ops.extend(operaciones(regla, wd, ap, ci, costo))

    try:
        fb = flujos_btc()
    except (RuntimeError, StopIteration) as e:
        fb = None
        avisos.append(f"No se pudieron bajar los flujos de los ETF de BTC ({e}). Esa regla queda sin calcular hoy.")
    for regla, f, vela, moneda, texto in ((R_BTC, fb, btc, "BTC", "{:,.0f} millones de US$"), (R_ETH, fe, eth, "ETH", "{:,.1f} mil ETH")):
        if f is None:
            continue
        if len(f) < DIAS_FLUJO:
            avisos.append(f"{regla}: faltan datos, hacen falta al menos {DIAS_FLUJO} días cargados.")
            continue
        if (hoy - f.index[-1]).days > 5:
            avisos.append(f"{regla}: el último dato es del {f.index[-1]:%d/%m/%Y}. La posición puede estar desactualizada"
                          + (": cargá los días que faltan." if moneda == "ETH" else "."))
        if moneda == "ETH" and (f.index.to_series().diff().dt.days > 5).any():
            avisos.append("Flujos ETF de ETH: hay más de 5 días seguidos sin datos en el medio. Revisá si falta cargar alguno.")
        suma = texto.format(f.iloc[-DIAS_FLUJO:].sum()).replace(",", "·").replace(".", ",").replace("·", ".")
        sumar(regla, posicion_flujos(f, amplio).to_frame(moneda), vela[["o"]].set_axis([moneda], axis=1), vela[["c"]].set_axis([moneda], axis=1),
              f.index[-1], f"Suma de {DIAS_FLUJO} días: {suma}")

    favor = int(canales_a_favor(cb).iloc[-1])
    sumar(R_TEND, posicion_tendencia(cb, amplio).to_frame("BTC"), btc[["o"]].set_axis(["BTC"], axis=1), btc[["c"]].set_axis(["BTC"], axis=1),
          cb.index[-1], f"{favor} de {len(CANALES)} canales a favor", registrar=False)

    if con_max:
        try:
            desde = min(INICIO, hoy) - pd.Timedelta(days=EDAD_MINIMA + 45)
            datos, fallas, aviso = datos_universo(desde)
            ap, ci, vo = (pd.DataFrame({b: d[k] for b, d in datos.items()}).reindex(pd.date_range(desde, hoy)) for k in "ocq")
            cerr = ci.index < hoy
            w, orden = posicion_maximos(ci[cerr], vo[cerr], amplio)
            top = orden[orden <= CANT_MONEDAS].sort_values().index
            w = w.loc[:, (w > 0).any() | w.columns.isin(top)]
            tiene = list(w.columns[w.iloc[-1] > 0])
            sumar(R_MAX, w, ap[w.columns], ci[w.columns], ci[cerr].index[-1], "En máximo: " + (", ".join(tiene) or "ninguna"))
            avisos += [aviso] if aviso else []
            if fallas:
                avisos.append(f"No se pudieron bajar {len(fallas)} monedas: {', '.join(fallas[:8])}. Si alguna es de las 20 mayores, el resultado cambia.")
        except RuntimeError as e:
            top = []
            avisos.append(f"No se pudieron bajar las monedas de Binance ({e}). Máximos de 50 días queda sin calcular.")

    for a in avisos:
        st.warning(a)
    st.subheader("Qué dice cada regla hoy")
    if not empezo:
        st.info(f"El seguimiento arranca el {INICIO:%d/%m/%Y} a las 00:00 UTC (21:00 de Argentina del día anterior). Por ahora se muestra solo el estado.")
    e = pd.DataFrame(estado, columns=["Regla", "Acción", "Capital usado %", "Último dato", "Detalle"])
    st.dataframe(e.style.map(color_accion, subset=["Acción"]).format({"Capital usado %": "{:.0f}", "Último dato": "{:%d/%m/%Y}"}),
                 hide_index=True, use_container_width=True)
    if con_max and len(top):
        st.caption("Las 20 de mayor volumen de este mes: " + ", ".join(top))

    if empezo:
        r_btc, r_eth = retornos(btc["o"], btc["c"], dias), retornos(eth["o"], eth["c"], dias)
        for n, r in (("Mantener BTC", r_btc), ("Mantener ETH", r_eth)):
            curvas[n] = (1 + r).cumprod() * (1 - costo) * capital
        t = pd.DataFrame(ops, columns=["Regla", "Moneda", "Compra", "Venta", "Estado", "Resultado %"])
        filas = []
        for n, c in curvas.items():
            pico = np.maximum.accumulate(np.r_[capital, c.values])[1:]
            q = t[(t["Regla"] == n) & (t["Estado"] == "Cerrada")]["Resultado %"]
            filas.append([n, c.iloc[-1], (c.iloc[-1] / capital - 1) * 100, (c.values / pico - 1).min() * 100,
                          len(q) if n in (R_BTC, R_ETH, R_MAX) else np.nan, (q > 0).mean() * 100 if len(q) else np.nan])
        st.subheader(f"Resultado desde el inicio ({len(dias)} días)")
        res = pd.DataFrame(filas, columns=["Regla", "Vale hoy US$", "Resultado %", "Caída máxima %", "Operaciones cerradas", "Ganadas %"])
        st.dataframe(res.style.format({"Vale hoy US$": "{:.2f}", "Resultado %": "{:+.1f}", "Caída máxima %": "{:.1f}", "Operaciones cerradas": "{:.0f}",
                                       "Ganadas %": "{:.0f}"}, na_rep="—", decimal=",", thousands="."), hide_index=True, use_container_width=True)
        limite = HISTORIA.set_index("Regla")["Caída máxima %"]
        for n, _, _, caida, *_ in filas:
            if n in limite and caida < limite[n]:
                st.error(f"{n}: ya cayó más que en toda la simulación ({caida:.0f}% contra {limite[n]}%). Es motivo para dejar de confiar en la regla.")
        st.line_chart(pd.DataFrame(curvas), y_label="US$")
        st.caption("Compará los flujos y la tendencia de BTC con Mantener BTC, y los flujos de ETH con Mantener ETH. Con pocas semanas, o con menos de "
                   "30 operaciones, la diferencia puede ser suerte.")
        if len(t):
            st.subheader("Operaciones")
            t = t.sort_values(["Compra", "Regla"], ascending=False)
            st.dataframe(t.style.format({"Compra": "{:%d/%m/%Y}", "Venta": lambda x: "—" if pd.isna(x) else f"{x:%d/%m/%Y}", "Resultado %": "{:+.1f}"}),
                         hide_index=True, use_container_width=True)
            st.download_button("Descargar operaciones para Excel", t.to_csv(index=False, sep=";", decimal=",", date_format="%d/%m/%Y").encode("utf-8-sig"),
                               "operaciones_papel.csv", "text/csv")
            st.caption("El resultado de cada operación es sobre lo invertido en ella. En máximos de 50 días cada moneda usa 1/20 del capital. "
                       "La tendencia de BTC no figura porque ajusta el tamaño casi todos los días.")

    with st.expander("Reglas exactas y qué dio la simulación"):
        st.markdown(f"""
- **{R_BTC} / {R_ETH}:** dentro si la suma de los últimos {DIAS_FLUJO} días de flujo es positiva. El dato de un día se usa {ESPERA_FLUJO} días después.
- **{R_TEND}:** nueve canales de {CANALES[0]} a {CANALES[-1]} días. Cuantos más estén a favor, más capital usa; lo reduce cuando BTC se mueve mucho.
- **{R_MAX}:** 1/20 del capital en cada una de las 20 monedas de mayor volumen que cerró en su máximo de {DIAS_MAXIMO} días. Sale cuando deja de hacerlo.
- Se compra y se vende en la apertura del día (00:00 UTC), sin apalancar y con costo en cada cambio de posición.""")
        st.dataframe(HISTORIA, hide_index=True, use_container_width=True)
        st.caption("Son resultados simulados sobre los mismos años en que se eligieron las reglas, así que lo esperable es que en vivo rindan menos.")
    st.caption("Data provided by SoSoValue, vía [TFTC](https://www.tftc.io/bitcoin-etf-flows) (flujos de BTC) · CoinGlass (flujos de ETH) · Binance (precios).")


if __name__ == "__main__":
    main()
