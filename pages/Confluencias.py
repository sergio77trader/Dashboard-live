import io
import time

import ccxt
import numpy as np
import pandas as pd
import requests
import streamlit as st

# ─────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────
st.set_page_config(layout="wide", page_title="SLY | CONFLUENCIA CRIPTO")

st.markdown("""
<style>
    .stApp { background-color: #FFFFFF; color: #1C1E21; }
    .stDataFrame { font-size: 11px; font-family: 'Roboto Mono', monospace; }
    h1 { color: #0D47A1; font-weight: 800; border-bottom: 3px solid #0D47A1; }
    .caja { padding: 15px; border-radius: 8px; margin-bottom: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.05); color: #1C1E21; }
    .alcista { background-color: #E8F5E9; border-left: 5px solid #2E7D32; }
    .bajista { background-color: #FFEBEE; border-left: 5px solid #C62828; }
    .titulo { font-weight: bold; font-size: 1.1em; }
</style>
""", unsafe_allow_html=True)

if "conf_filas" not in st.session_state:
    st.session_state["conf_filas"] = {}

HORA = 3_600_000
DURACION = {"30m": HORA // 2, "1h": HORA, "4h": 4 * HORA, "1d": 24 * HORA, "1w": 168 * HORA}
TF_OPTIONS = {"30 MIN": "30m", "1 HS": "1h", "4 HS": "4h", "1 DIA": "1d", "1 SEMANA": "1w"}
LUNES = 96 * HORA  # las semanas empiezan el lunes, igual que en TradingView
VELAS = 1500
NAN = float("nan")

CRYPTO_SECTORS = {
    "LEADER": ["BTC", "ETH"],
    "LAYER 1": ["SOL", "ADA", "DOT", "AVAX", "NEAR", "ALGO", "XRP", "TRX", "SUI", "APT", "TON", "LTC", "BCH", "ATOM"],
    "DEFI/L2": ["ARB", "OP", "LINK", "UNI", "AAVE", "LDO", "POL", "ENA", "INJ", "ONDO"],
    "AI/DEPIN": ["RENDER", "FET", "FIL", "THETA", "TAO", "WLD"],
    "MEMES": ["DOGE", "SHIB", "PEPE", "BONK", "FLOKI", "WIF", "TRUMP", "PENGU", "PUMP"],
    "EXCHANGE": ["BNB", "KCS", "OKB"],
    "PRIVACIDAD": ["ZEC", "XMR", "DASH"],
}
EXCLUIR = {"USDC", "DAI", "PAX", "USDP", "TUSD", "FDUSD", "USDE", "USD1", "USDD", "PYUSD", "EUR", "EURI", "RLUSD", "USDT"}


def sector(base):
    return next((s for s, lista in CRYPTO_SECTORS.items() if base in lista), "ALTCOINS / OTROS")


# ─────────────────────────────────────────────
# DATOS: Binance (futuros y spot); KuCoin queda de respaldo si Binance bloquea el servidor
# ─────────────────────────────────────────────
BINANCE = {"Binance futuros": "https://fapi.binance.com/fapi/v1", "Binance spot": "https://data-api.binance.vision/api/v3"}
TOPE = {"Binance futuros": 1000, "Binance spot": 1000, "KuCoin": VELAS}


@st.cache_resource
def get_exchange():
    return ccxt.kucoin({"enableRateLimit": True})


@st.cache_resource
def get_http():
    return requests.Session()


class SinDatos(Exception):
    pass


def pedir(fuente, ruta, **par):
    error = "sin respuesta"
    for _ in range(3):
        try:
            r = get_http().get(BINANCE[fuente] + ruta, params=par, timeout=20)
        except requests.RequestException as e:
            error = type(e).__name__
            time.sleep(1)
            continue
        if r.status_code == 200:
            if int(r.headers.get("x-mbx-used-weight-1m", 0)) > 1900:
                time.sleep(61 - time.time() % 60)  # respeta el límite de consultas por minuto
            return r.json()
        error = f"HTTP {r.status_code}"
        if r.status_code in (403, 451):
            break  # bloqueo por ubicación: insistir no sirve
        time.sleep(min(int(r.headers.get("Retry-After", 20)), 60) if r.status_code in (418, 429) else 1)
    raise SinDatos(error)


def fetch_symbols():
    """Devuelve [(par, fuente)] de mayor a menor volumen y los avisos de conexión."""
    sal, avisos = {}, []
    for fuente in BINANCE:
        try:
            info = pedir(fuente, "/exchangeInfo")["symbols"]
            vol = {x["symbol"]: float(x["quoteVolume"]) for x in pedir(fuente, "/ticker/24hr")}
        except SinDatos as e:
            avisos.append(f"{fuente}: {e}")
            continue
        for m in info:
            base = m["baseAsset"]
            if m["quoteAsset"] != "USDT" or m["status"] != "TRADING" or base in EXCLUIR:
                continue
            if fuente == "Binance futuros" and (m["contractType"] != "PERPETUAL" or m.get("underlyingType", "COIN") != "COIN"):
                continue
            if base not in sal and "1000" + base not in sal:
                sal[base] = (vol.get(m["symbol"], 0), fuente)
    if not sal:
        ex = get_exchange()
        tk = ex.fetch_tickers()
        for s, m in ex.load_markets(True).items():
            if m.get("spot") and m.get("active") and m["quote"] == "USDT" and m["base"] not in EXCLUIR \
                    and not m["base"].endswith(("3L", "3S")):
                sal[m["base"]] = (tk.get(s, {}).get("quoteVolume") or 0, "KuCoin")
    return [(b + "/USDT", f) for b, (_, f) in sorted(sal.items(), key=lambda x: -x[1][0])], avisos


def bajar(sym, tf, fuente):
    if fuente == "KuCoin":
        if tf == "1w":
            return armar_semanal(bajar(sym, "1d", fuente))
        k = get_exchange().fetch_ohlcv(sym, timeframe=tf, limit=VELAS)
    else:
        k = pedir(fuente, "/klines", symbol=sym.replace("/", ""), interval=tf, limit=TOPE[fuente])
    return np.array([[float(v) for v in x[:5]] for x in k]).reshape(-1, 5)


def armar_semanal(d):
    """Arma las velas semanales (lunes a domingo) con las diarias."""
    sem = (d[:, 0] - LUNES) // DURACION["1w"]
    cortes = np.flatnonzero(np.r_[True, sem[1:] != sem[:-1]])
    if len(d) >= VELAS - 1 and len(cortes) > 1:  # la primera semana quedó cortada
        d, cortes = d[cortes[1]:], cortes[1:] - cortes[1]
        sem = (d[:, 0] - LUNES) // DURACION["1w"]
    fines = np.r_[cortes[1:], len(d)]
    return np.array([[sem[a] * DURACION["1w"] + LUNES, d[a, 1], d[a:b, 2].max(), d[a:b, 3].min(), d[b - 1, 4]]
                     for a, b in zip(cortes, fines)], dtype=float).reshape(-1, 5)


# ─────────────────────────────────────────────
# INDICADORES (mismas fórmulas que en TradingView)
# ─────────────────────────────────────────────
def suavizar(x, n, alfa):
    sal = [NAN] * len(x)
    ini = next((i for i, v in enumerate(x) if v == v), len(x))
    if ini + n > len(x):
        return sal
    v = sum(x[ini:ini + n]) / n
    sal[ini + n - 1] = v
    for i in range(ini + n, len(x)):
        v += alfa * (x[i] - v)
        sal[i] = v
    return sal


def ema(x, n):
    return suavizar(x, n, 2 / (n + 1))


def rma(x, n):
    return suavizar(x, n, 1 / n)


def dema(x, n):
    e1 = ema(x, n)
    return [2 * a - b for a, b in zip(e1, ema(e1, n))]


def macd_pro(c):
    linea = [a - b for a, b in zip(dema(c, 12), dema(c, 26))]
    return [a - b for a, b in zip(linea, ema(linea, 9))]


def rsi_pro(c):
    dif = [NAN] + [b - a for a, b in zip(c, c[1:])]
    sube = rma([NAN if x != x else max(x, 0) for x in dif], 14)
    baja = rma([NAN if x != x else max(-x, 0) for x in dif], 14)
    return dema([NAN if a != a else 100.0 if b == 0 else 100 - 100 / (1 + a / b) for a, b in zip(sube, baja)], 5)


def estructura(k, izq, der, max_act=2):
    """Dirección vela por vela (1 alcista, -1 bajista, 0 lateral) y zonas activas al final."""
    o, h, l, c = (k[:, i].tolist() for i in range(1, 5))
    tr = [h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(c))]
    atr = rma(tr, 14)
    zonas, dires = [], []
    max_ant = max_ult = max_base = min_ant = min_ult = min_base = NAN
    max_vivo = max_hecho = min_vivo = min_hecho = False

    def agregar(lado, arriba, abajo):
        zonas.append((lado, arriba, abajo))
        mismas = [z for z in zonas if z[0] == lado]
        if len(mismas) > max_act:
            zonas.remove(mismas[0])

    for i in range(len(c)):
        p, a = i - der, atr[i]
        if p >= izq:
            hp, lp = h[p], l[p]
            if hp >= max(h[p - izq:p]) and hp > max(h[p + 1:i + 1]):
                max_ant, max_ult = max_ult, hp
                max_base = hp - max(min(hp - max(o[p], c[p]), a), a * 0.15)
                max_vivo, max_hecho = True, False
            if lp <= min(l[p - izq:p]) and lp < min(l[p + 1:i + 1]):
                min_ant, min_ult = min_ult, lp
                min_base = lp + max(min(min(o[p], c[p]) - lp, a), a * 0.15)
                min_vivo, min_hecho = True, False
        if c[i] > max_ult:
            max_vivo = False
        if c[i] < min_ult:
            min_vivo = False
        zonas[:] = [z for z in zonas if not (c[i] > z[1] if z[0] == 1 else c[i] < z[2])]
        baja = max_ult < max_ant and min_ult < min_ant and max_vivo
        sube = max_ult > max_ant and min_ult > min_ant and min_vivo
        dires.append(1 if sube else -1 if baja else 0)
        if dires[-1]:
            if not max_hecho and max_vivo:
                agregar(1, max_ult, max_base)
                max_hecho = True
            if not min_hecho and min_vivo:
                agregar(-1, min_base, min_ult)
                min_hecho = True
    return np.array(dires, dtype=int), zonas


# ─────────────────────────────────────────────
# ÚLTIMA CONFLUENCIA (regla del indicador de TradingView)
# ─────────────────────────────────────────────
def analizar(sym, fuente, tf, usadas, minimo, izq, der):
    ahora = int(time.time() * 1000)
    k = {x: bajar(sym, x, fuente) for x in {tf, *usadas}}
    if len(k[tf]) < 3:
        return None

    est, zonas, cierres, inicio = {}, {}, {}, 0
    for x in usadas:
        cerr = k[x][k[x][:, 0] + DURACION[x] <= ahora]
        est[x], zonas[x] = estructura(cerr, izq, der[x])
        cierres[x] = cerr[:, 0] + DURACION[x]
        if len(k[x]) >= TOPE[fuente] - 1 and x != "1w":
            inicio = max(inicio, k[x][0, 0])

    # La confluencia solo cambia cuando cierra una vela de las temporalidades usadas. Si el gráfico
    # es más chico, alcanza con recorrer la menor de ellas; así se ve más historia.
    menor = min(usadas, key=DURACION.get)
    grilla = k[tf] if DURACION[tf] >= DURACION[menor] else k[menor]
    grilla = grilla[grilla[:, 0] >= inicio]
    t = grilla[:, 0]
    suma_f, suma_c, actual = np.zeros(len(t), int), np.zeros(len(t), int), {}
    for x in usadas:
        if DURACION[x] >= DURACION[tf]:
            hasta = t
        else:  # temporalidad menor que la del gráfico: usa su última vela, como el script
            hasta = np.minimum(t + DURACION[tf] - DURACION[x], ahora)
        pos = np.searchsorted(cierres[x], hasta, side="right") - 1
        d = np.where(pos >= 0, est[x][pos], 0) if len(est[x]) else np.zeros(len(t), int)
        actual[x] = int(d[-1])
        suma_f += d == 1
        suma_c += d == -1
    conf = np.where((suma_f >= minimo) & (suma_c == 0), 1, np.where((suma_c >= minimo) & (suma_f == 0), -1, 0))

    precio = k[tf][-1, 4]
    # Precio cuando aparece la señal: apertura si usa datos ya cerrados, cierre si espera velas menores
    precios = grilla[:, 1] if all(DURACION[x] >= DURACION[tf] for x in usadas) else grilla[:, 4]
    fecha = lambda ms: pd.Timestamp(int(ms), unit="ms", tz="America/Argentina/Buenos_Aires").tz_localize(None)
    ult = {"lado": 0, "desde": pd.NaT, "hasta": pd.NaT, "vigente": False, "entrada": NAN, "mov": NAN}
    con = np.flatnonzero(conf)
    if len(con):
        fin = ini = con[-1]
        while ini > 0 and conf[ini - 1] == conf[fin]:
            ini -= 1
        vigente = fin == len(conf) - 1
        salida = precio if vigente else precios[fin + 1]
        ult = {"lado": int(conf[fin]), "desde": fecha(t[ini]), "hasta": pd.NaT if vigente else fecha(t[fin + 1]),
               "vigente": vigente, "entrada": precios[ini],
               "mov": (salida / precios[ini] - 1) * 100 * int(conf[fin])}

    alto, bajo = k[tf][-1, 2], k[tf][-1, 3]
    toca = {z[0] for x in usadas for z in zonas[x] if alto >= z[2] and bajo <= z[1]}
    c = k[tf][:, 4].tolist()
    return {"ult": ult, "actual": actual, "precio": precio, "toca": toca,
            "macd": macd_pro(c)[-2:], "rsi": rsi_pro(c)[-2:]}


def sube_baja(par):
    if par[0] != par[0] or par[1] != par[1]:
        return "SIN DATOS"
    return "SUBE 🟢" if par[1] > par[0] else "BAJA 🔴"


TXT = {1: "ALCISTA 🟢", -1: "BAJISTA 🔴", 0: "LATERAL ⚪"}
NOMBRE = {v: n for n, v in TF_OPTIONS.items()}


def hora(f):
    return "-" if pd.isna(f) else f.strftime("%H:%M")


def fila(sym, tf, r):
    u, base = r["ult"], sym.split("/")[0]
    h, rs = r["macd"][-1], r["rsi"][-1]
    sal = {
        "Activo": base,
        "Temporalidad": NOMBRE[tf],
        "Última confluencia": TXT[u["lado"]] if u["lado"] else "SIN SEÑAL",
        "Fecha alerta": pd.to_datetime(u["desde"]).floor("D"),
        "Hora alerta": hora(u["desde"]),
        "MACD": sube_baja(r["macd"]),
        "RSI": sube_baja(r["rsi"]),
        "Estado": "VIGENTE ✅" if u["vigente"] else "CERRADA ⚪" if u["lado"] else "-",
        "Fecha cierre": pd.to_datetime(u["hasta"]).floor("D"),
        "Hora cierre": hora(u["hasta"]),
        "Precio señal": u["entrada"],
        "Precio": r["precio"],
        "A favor %": round(u["mov"], 2),
    }
    for x in ("1w", "1d", "4h", "1h", "30m"):
        if x in r["actual"]:
            sal["Estr. " + NOMBRE[x]] = TXT[r["actual"][x]]
    sal["Precio en"] = ("SOPORTE Y RESISTENCIA" if len(r["toca"]) == 2 else "SOPORTE" if -1 in r["toca"]
                        else "RESISTENCIA" if 1 in r["toca"] else "FUERA DE ZONAS")
    sal["Zona MACD"] = "-" if h != h else "SOBRE 0" if h > 0 else "BAJO 0"
    sal["Valor RSI"] = round(rs, 1)
    sal["Sector"] = sector(base)
    return sal


# ─────────────────────────────────────────────
# INTERFAZ
# ─────────────────────────────────────────────
st.title("🧭 SLY | CONFLUENCIA CRIPTO")

with st.sidebar:
    st.header("⚙️ Radar Ops")
    etiqueta = st.selectbox("Temporalidad:", list(TF_OPTIONS), index=2)
    tf = TF_OPTIONS[etiqueta]

    with st.expander("Ajustes de la confluencia"):
        usadas = st.multiselect("Estructuras que cuentan", ["1w", "1d", "4h", "1h", "30m"], default=["1w", "1d", "4h"],
                                format_func=NOMBRE.get, help="Tu script usa semanal, diario y 4 horas.")
        minimo = st.number_input("Temporalidades de acuerdo", 1, 5, 2)
        izq = st.number_input("Velas a la izquierda del giro", 1, 20, 5)
        der = {x: st.number_input(f"Confirmación {NOMBRE[x]} (velas)", 1, 20, 3 if x == "1w" else 5)
               for x in ("1w", "1d", "4h", "1h", "30m")}

    if st.button("📡 Sincronizar Mercado"):
        try:
            with st.spinner("Buscando criptos…"):
                lista, ok = fetch_symbols()
            st.session_state["conf_lista"], st.session_state["conf_avisos"] = lista, ok
        except ccxt.BaseError as e:
            st.error(f"No respondieron ni Binance ni KuCoin: {type(e).__name__}")

    if st.session_state.get("conf_lista"):
        lista = st.session_state["conf_lista"]
        cuenta = pd.Series([f_ for _, f_ in lista]).value_counts()
        st.caption(f"{len(lista)} criptos: " + ", ".join(f"{n} de {f_}" for f_, n in cuenta.items()))
        if st.session_state["conf_avisos"]:
            st.warning("No respondió " + " | ".join(st.session_state["conf_avisos"]))
        lote = int(st.number_input("Criptos por lote:", 10, 100, 50))
        total = -(-len(lista) // lote)
        elegido = st.selectbox("Lote:", range(total + 1),
                               format_func=lambda x: f"Lote {x + 1}" if x < total else "TODOS (tarda varios minutos)")
        if st.button("🚀 ACTUALIZAR Y ACUMULAR", type="primary", disabled=not usadas):
            grupo = lista if elegido == total else lista[elegido * lote:(elegido + 1) * lote]
            barra, fallos = st.progress(0.0), []
            for i, (sym, fuente) in enumerate(grupo):
                barra.progress((i + 1) / len(grupo), text=f"Analizando {etiqueta}: {sym}")
                try:
                    r = analizar(sym, fuente, tf, usadas, int(minimo), int(izq), {x: int(v) for x, v in der.items()})
                    if r:
                        st.session_state["conf_filas"][(tf, sym)] = {**fila(sym, tf, r), "Fuente": fuente}
                    else:
                        fallos.append(sym)
                except (ccxt.BaseError, SinDatos):
                    fallos.append(sym)
            st.session_state["conf_fallos"] = fallos
            st.rerun()

    if st.button("🗑️ Limpiar Memoria"):
        st.session_state["conf_filas"] = {}
        st.session_state["conf_fallos"] = []
        st.rerun()

if st.session_state.get("conf_fallos"):
    st.warning("Sin datos en la última carga: " + ", ".join(s.split("/")[0] for s in st.session_state["conf_fallos"]))

datos = [v for (t_, _), v in st.session_state["conf_filas"].items() if t_ == tf]
if not datos:
    st.info(f"👈 Sincronizá el mercado y analizá un lote en {etiqueta}.")
    st.stop()

df = pd.DataFrame(datos)
for c in ("Fecha alerta", "Fecha cierre"):
    df[c] = pd.to_datetime(df[c])
vig = df[df["Estado"] == "VIGENTE ✅"]

st.subheader(f"📊 CONFLUENCIAS VIGENTES ({etiqueta})")
for lado, clase in (("ALCISTA 🟢", "alcista"), ("BAJISTA 🔴", "bajista")):
    g = vig[vig["Última confluencia"] == lado]
    st.markdown(f"**{lado}: {len(g)}**")
    cols = st.columns(3)
    for i, (sec, act) in enumerate(g.groupby("Sector")["Activo"]):
        cols[i % 3].markdown(f"<div class='caja {clase}'><div class='titulo'>{sec}: {len(act)}</div>"
                             f"<div style='font-size:0.85em;'>{', '.join(act)}</div></div>", unsafe_allow_html=True)

st.subheader(f"📋 Última confluencia por cripto ({etiqueta})")
f = st.columns(3)
f_lado = f[0].selectbox("Confluencia", ["Todas", "ALCISTA 🟢", "BAJISTA 🔴"])
f_est = f[1].selectbox("Estado", ["Todos", "VIGENTE ✅", "CERRADA ⚪"])
f_txt = f[2].text_input("Buscar").strip().upper()
ver = df
if f_lado != "Todas":
    ver = ver[ver["Última confluencia"] == f_lado]
if f_est != "Todos":
    ver = ver[ver["Estado"] == f_est]
if f_txt:
    ver = ver[ver["Activo"].str.contains(f_txt, regex=False)]
ver = ver.sort_values(["Estado", "Fecha alerta", "Hora alerta"], ascending=False)


def colorear(v):
    v = str(v)
    if any(x in v for x in ("ALCISTA", "SUBE", "VIGENTE")) or v in ("SOBRE 0", "SOPORTE"):
        return "background-color: #C8E6C9; color: #1B5E20; font-weight: bold;"
    if any(x in v for x in ("BAJISTA", "BAJA")) or v in ("BAJO 0", "RESISTENCIA"):
        return "background-color: #FFCDD2; color: #B71C1C; font-weight: bold;"
    return ""


textos = [c for c in ver.columns if c.startswith(("Última", "Estado", "Estr.", "Precio en", "MACD", "Zona", "RSI"))]
st.dataframe(ver.style.map(colorear, subset=textos)
             .format({"Precio señal": "{:.6g}", "Precio": "{:.6g}", "A favor %": "{:.2f}", "Valor RSI": "{:.1f}",
                      "Fecha alerta": "{:%d/%m/%Y}", "Fecha cierre": "{:%d/%m/%Y}"}, na_rep="-"),
             hide_index=True, height=600)

archivo = io.BytesIO()
with pd.ExcelWriter(archivo, engine="openpyxl", datetime_format="DD/MM/YYYY") as libro:
    ver.to_excel(libro, index=False, sheet_name="Confluencia")
st.download_button("⬇️ Descargar Excel", archivo.getvalue(), f"confluencia_{tf}.xlsx")

st.caption("Estructura calculada con velas cerradas. Fecha y hora de alerta: cuándo empezó la confluencia. MACD (PRO) y RSI (PRO) comparan la vela actual con la anterior, así que "
           "pueden cambiar hasta el cierre; son solo informativos. 'A favor %' es cuánto se movió el precio en la dirección "
           "de la confluencia, sin costos. Hora argentina. No es recomendación de inversión.")
