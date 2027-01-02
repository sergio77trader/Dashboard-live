# SLY - Confluencia Binance: estructura + MACD PRO + RSI PRO en 1S, 1D, 4h, 1h y 30m
# Usa solo velas cerradas, para que la lectura no cambie mientras la vela se forma.
import io
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="SLY Confluencia Binance", page_icon="🧭", layout="wide")

NAN = float("nan")
HORA = 3_600_000
# nombre: (intervalo de Binance, duración en ms, velas de confirmación del giro)
TFS = {
    "1S": ("1w", 168 * HORA, 3),
    "1D": ("1d", 24 * HORA, 5),
    "4h": ("4h", 4 * HORA, 5),
    "1h": ("1h", HORA, 5),
    "30m": ("30m", HORA // 2, 5),
}
LUNES = 96 * HORA  # las velas semanales de Binance abren el lunes
VELAS = 499
FUENTES = {
    "Futuros": ("https://fapi.binance.com", "/fapi/v1", 2400),
    "Spot": ("https://data-api.binance.vision", "/api/v3", 6000),
}
ESTABLES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "EUR", "EURI", "AEUR", "USD1", "USDE",
            "BFUSD", "XUSD", "RLUSD", "USDD", "UST", "USTC", "GBP", "TRY", "BRL", "U"}


# ───────────────────────── Descarga ─────────────────────────
@st.cache_resource
def memoria():
    return {"velas": {}, "calc": {}, "peso": {}, "llave": threading.Lock(), "http": requests.Session()}


M = memoria()


def pedir(fuente, ruta, **par):
    base, pre, limite = FUENTES[fuente]
    error = "sin respuesta"
    for _ in range(4):
        minuto = int(time.time() // 60)
        with M["llave"]:
            m, usado = M["peso"].get(fuente, (minuto, 0))
        if m == minuto and usado > limite * 0.75:
            time.sleep(61 - time.time() % 60)  # espera al minuto siguiente para no pasar el límite
        try:
            r = M["http"].get(base + pre + ruta, params=par, timeout=20)
        except requests.RequestException as e:
            error = type(e).__name__
            time.sleep(1)
            continue
        peso = r.headers.get("x-mbx-used-weight-1m")
        if peso:
            with M["llave"]:
                M["peso"][fuente] = (int(time.time() // 60), int(peso))
        if r.status_code == 200:
            return r.json()
        error = f"HTTP {r.status_code}"
        if r.status_code in (403, 451):
            break  # bloqueo por ubicación: insistir no sirve
        if r.status_code in (418, 429):
            time.sleep(min(int(r.headers.get("Retry-After", 30)), 60))
        else:
            time.sleep(1)
    raise RuntimeError(error)


@st.cache_data(ttl=3600, show_spinner=False)
def universo(fuente):
    datos = pedir(fuente, "/exchangeInfo")["symbols"]
    sal = {}
    for s in datos:
        if s["quoteAsset"] != "USDT" or s["status"] != "TRADING" or s["baseAsset"] in ESTABLES:
            continue
        if fuente == "Futuros":
            if s.get("contractType") != "PERPETUAL" or s.get("underlyingType", "COIN") != "COIN":
                continue
        elif not s.get("isSpotTradingAllowed", True):
            continue
        sal[s["symbol"]] = s["baseAsset"]
    return sal


@st.cache_data(ttl=60, show_spinner=False)
def cotizaciones(fuente, _momento):
    return {
        x["symbol"]: (float(x["lastPrice"]), float(x["priceChangePercent"]), float(x["quoteVolume"]))
        for x in pedir(fuente, "/ticker/24hr")
    }


def turno(tf, ahora):
    """Número de la vela en curso. Mientras no cambie, no hace falta volver a descargar."""
    return (ahora - (LUNES if tf == "1S" else 0)) // TFS[tf][1]


def bajar(fuente, s, tf, ahora):
    k = pedir(fuente, "/klines", symbol=s, interval=TFS[tf][0], limit=VELAS)
    k = [x for x in k if x[6] < ahora]
    a = np.array([[float(x[i]) for i in (0, 1, 2, 3, 4, 5)] for x in k]).reshape(-1, 6)
    M["velas"][(fuente, s, tf)] = (turno(tf, ahora), a)


# ───────────────────────── Indicadores (iguales a los de TradingView) ─────────────────────────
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
    e2 = ema(e1, n)
    return [2 * a - b for a, b in zip(e1, e2)]


def resta(a, b):
    return [x - y for x, y in zip(a, b)]


def macd_pro(c):
    linea = resta(dema(c, 12), dema(c, 26))
    h = resta(linea, ema(linea, 9))
    if len(h) < 3 or h[-3] != h[-3]:
        return 0, False, None
    h2, h1, h0 = h[-3:]
    d = 1 if h0 > 0 else -1
    sube = h0 > h1
    largo = (h0 > 0 >= h1) or (sube and h1 < h2 and h0 < 0)
    corto = (h0 < 0 <= h1) or (h0 < h1 and h1 > h2 and h0 > 0)
    return d, sube if d == 1 else not sube, "L" if largo else "S" if corto else None


def macd_macro(c):
    linea = resta(ema(c, 12), ema(c, 26))
    sig = ema(linea, 9)
    if not c or sig[-1] != sig[-1]:
        return 0
    return 1 if linea[-1] > sig[-1] else -1


def rsi_pro(c, v):
    if len(c) < 50:
        return 0, False, NAN, []
    d = [NAN] + resta(c[1:], c[:-1])
    sube = rma([max(x, 0) if x == x else NAN for x in d], 14)
    baja = rma([max(-x, 0) if x == x else NAN for x in d], 14)
    crudo = [NAN if a != a else 100.0 if b == 0 else 100 - 100 / (1 + a / b) for a, b in zip(sube, baja)]
    r = dema(crudo, 5)
    if r[-21] != r[-21]:
        return 0, False, NAN, []
    u, a = np.array(r[-20:]), np.array(r[-21:-1])
    vol = np.array(v[-20:])
    desv = vol.std()
    z = (vol[-1] - vol.mean()) / desv if desv > 0 else 0
    r1, r0 = r[-2], r[-1]
    sen = []
    if r0 > 50 >= r1 and z > 1.5:
        sen.append("ALPHA IN")
    if r0 < u.mean() + 2 * u.std() and r1 >= a.mean() + 2 * a.std():
        sen.append("agotamiento arriba")
    if r0 > u.mean() - 2 * u.std() and r1 <= a.mean() - 2 * a.std():
        sen.append("agotamiento abajo")
    lado = 1 if r0 > 50 else -1
    return lado, (r0 > r1) if lado == 1 else (r0 < r1), r0, sen


def estructura(o, h, l, c, izq, der, max_act):
    """Devuelve la dirección (1 alcista, -1 bajista, 0 lateral) y las zonas activas."""
    n = len(c)
    tr = [h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(n)]
    atr = rma(tr, 14)
    zonas = []  # [lado, arriba, abajo, nombre]; lado 1 = resistencia, -1 = soporte
    max_ant = max_ult = max_base = min_ant = min_ult = min_base = NAN
    max_vivo = max_hecho = min_vivo = min_hecho = False
    dire = 0

    def agregar(lado, arriba, abajo, nombre):
        zonas.append([lado, arriba, abajo, nombre])
        mismas = [z for z in zonas if z[0] == lado]
        if len(mismas) > max_act:
            zonas.remove(mismas[0])

    for i in range(n):
        p, a, cie = i - der, atr[i], c[i]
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
        if cie > max_ult:
            max_vivo = False
        if cie < min_ult:
            min_vivo = False
        # Un cierre del otro lado rompe la zona
        zonas[:] = [z for z in zonas if not (cie > z[1] if z[0] == 1 else cie < z[2])]
        baja = max_ult < max_ant and min_ult < min_ant and max_vivo
        sube = max_ult > max_ant and min_ult > min_ant and min_vivo
        dire = 1 if sube else -1 if baja else 0
        if dire:
            if not max_hecho and max_vivo:
                agregar(1, max_ult, max_base, "Máx. más alto" if sube else "Máx. más bajo")
                max_hecho = True
            if not min_hecho and min_vivo:
                agregar(-1, min_base, min_ult, "Mín. más alto" if sube else "Mín. más bajo")
                min_hecho = True
    return dire, zonas


def calcular(fuente, s, tf, izq, der, max_act):
    clave = (fuente, s, tf)
    if clave not in M["velas"]:
        return None
    marca, a = M["velas"][clave]
    firma = (marca, izq, der, max_act)
    previo = M["calc"].get(clave)
    if previo and previo[0] == firma:
        return previo[1]
    o, h, l, c, v = (a[:, i].tolist() for i in range(1, 6))
    res = {
        "est": estructura(o, h, l, c, izq, der, max_act),
        "macd": macd_pro(c),
        "rsi": rsi_pro(c, v),
        "macro": macd_macro(c) if tf == "1S" else 0,
    }
    M["calc"][clave] = (firma, res)
    return res


# ───────────────────────── Pantalla ─────────────────────────
st.title("🧭 SLY - Confluencia Binance")
st.caption("Estructura de máximos y mínimos + MACD PRO + RSI PRO. Solo velas cerradas. No es recomendación de inversión.")

with st.sidebar:
    st.header("Datos")
    origen = st.selectbox("Mercado", ["Automático", "Futuros", "Spot"],
                          help="Automático prueba futuros y, si Binance los bloquea, pasa a spot.")
    vol_min = st.number_input("Volumen mínimo 24 h (millones USDT)", 0.0, value=0.0, step=5.0,
                              help="0 = todas. Subirlo acelera mucho la primera carga.")
    st.header("Confluencia")
    activas = st.multiselect("Temporalidades", list(TFS), default=list(TFS))
    min_est = st.slider("Mínimo de acuerdo en estructura", 1, 5, 2,
                        help="Igual que en TradingView: si una temporalidad está en contra, no hay confluencia.")
    min_ind = st.slider("Mínimo de acuerdo en MACD y RSI", 1, 5, 3)
    usar_macro = st.checkbox("Exigir MACD semanal a favor", True,
                             help="Es el filtro macro del MACD PRO. Las criptos muy nuevas no tienen historia para calcularlo.")
    with st.expander("Ajustes de estructura"):
        izq = st.number_input("Velas a la izquierda del giro", 1, 20, 5)
        max_act = st.number_input("Zonas activas por lado", 1, 10, 2)
        der = {tf: st.number_input(f"Confirmación {tf}", 1, 20, TFS[tf][2]) for tf in TFS}

if st.button("🔄 Analizar / actualizar", type="primary"):
    st.session_state["momento"] = int(time.time() * 1000)
if "momento" not in st.session_state:
    st.info("Tocá **Analizar**. La primera carga con todas las criptos puede tardar varios minutos por el límite de "
            "consultas de Binance; las siguientes solo bajan las velas nuevas.")
    st.stop()
if not activas:
    st.warning("Elegí al menos una temporalidad.")
    st.stop()

ahora = st.session_state["momento"]
activas = [tf for tf in TFS if tf in activas]
fuente, errores = None, []
for f in (["Futuros", "Spot"] if origen == "Automático" else [origen]):
    try:
        monedas, cot = universo(f), cotizaciones(f, ahora)
        fuente = f
        break
    except Exception as e:
        errores.append(f"{f}: {e}")
if fuente is None:
    st.error("Binance no respondió. " + " | ".join(errores))
    st.stop()
if errores:
    st.warning("Binance bloqueó los futuros desde este servidor (" + errores[0] + "). Uso datos de spot: "
               "faltan las criptos que solo cotizan en futuros.")

lista = sorted((s for s in monedas if s in cot and cot[s][2] >= vol_min * 1e6), key=lambda s: -cot[s][2])
bajables = activas + (["1S"] if usar_macro and "1S" not in activas else [])
faltan = [(s, tf) for s in lista for tf in bajables
          if M["velas"].get((fuente, s, tf), (-1,))[0] < turno(tf, ahora)]
fallos = 0
if faltan:
    barra = st.progress(0.0, "Descargando velas…")
    with ThreadPoolExecutor(8) as ex:
        tareas = [ex.submit(bajar, fuente, s, tf, ahora) for s, tf in faltan]
        for i, t in enumerate(as_completed(tareas), 1):
            if t.exception():
                fallos += 1
            if i % 10 == 0 or i == len(tareas):
                barra.progress(i / len(tareas), f"Descargando velas: {i} de {len(tareas)}")
    barra.empty()
if fallos:
    st.warning(f"No se pudieron actualizar {fallos} series de velas. Tocá Analizar para reintentar.")


def acuerdo(valores, minimo, estricto):
    f, c = valores.count(1), valores.count(-1)
    if f >= minimo and (c == 0 if estricto else f > c):
        return 1
    if c >= minimo and (f == 0 if estricto else c > f):
        return -1
    return 0


PUNTO = {1: "🟢", -1: "🔴", 0: "⚪"}
LADO = {1: "LONG", -1: "SHORT", 0: "—"}


def icono(d, fuerte):
    return PUNTO[d] + ("" if d == 0 else " fuerte" if fuerte else " débil")


filas, detalle = [], {}
for s in lista:
    res = {tf: calcular(fuente, s, tf, int(izq), int(der[tf]), int(max_act)) for tf in bajables}
    if any(res[tf] is None for tf in activas):
        continue
    precio, cambio, vol = cot[s]
    est = [res[tf]["est"][0] for tf in activas]
    mac = [res[tf]["macd"][0] for tf in activas]
    rsi = [res[tf]["rsi"][0] for tf in activas]
    macro = res["1S"]["macro"] if res.get("1S") else 0
    ce = acuerdo(est, min_est, True)
    cm, cr = acuerdo(mac, min_ind, False), acuerdo(rsi, min_ind, False)
    if usar_macro and macro != cm:
        cm = 0
    if ce == 0:
        nivel = "Sin confluencia"
    elif cm == ce and cr == ce:
        nivel = "COMPLETA"
    elif cm == ce:
        nivel = "Estructura + MACD"
    elif cr == ce:
        nivel = "Estructura + RSI"
    else:
        nivel = "Solo estructura"
    sop = [tf for tf in activas if any(z[0] == -1 and z[2] <= precio <= z[1] for z in res[tf]["est"][1])]
    rst = [tf for tf in activas if any(z[0] == 1 and z[2] <= precio <= z[1] for z in res[tf]["est"][1])]
    zona = " | ".join(x for x in ("Soporte " + ", ".join(sop) if sop else "",
                                  "Resistencia " + ", ".join(rst) if rst else "") if x) or "Fuera de zonas"
    sen = []
    for tf in activas:
        g = res[tf]["macd"][2]
        if g and (not usar_macro or macro == (1 if g == "L" else -1)):
            sen.append(f"{tf}: giro MACD {'long' if g == 'L' else 'short'}")
        sen += [f"{tf}: RSI {x}" for x in res[tf]["rsi"][3]]
    fila = {
        "Cripto": monedas[s], "Lado": LADO[ce], "Confluencia": nivel,
        "Puntaje": sum(est) + sum(mac) + sum(rsi),
        "Zona a favor": "⭐" if (ce == 1 and sop) or (ce == -1 and rst) else "",
        "Precio": precio, "24h %": cambio, "Volumen (M)": vol / 1e6, "Precio en": zona,
        "MACD semanal": PUNTO[macro],
    }
    for tf in activas:
        fila[f"Estr. {tf}"] = PUNTO[res[tf]["est"][0]]
    for tf in activas:
        fila[f"MACD {tf}"] = icono(*res[tf]["macd"][:2])
    for tf in activas:
        d, fuerte, valor, _ = res[tf]["rsi"]
        fila[f"RSI {tf}"] = PUNTO[d] + ("" if valor != valor else f" {valor:.0f} " + ("fuerte" if fuerte else "débil"))
    fila["Señales última vela"] = " · ".join(sen)
    filas.append(fila)
    detalle[monedas[s]] = (precio, res)

if not filas:
    st.warning("No quedó ninguna cripto con datos. Bajá el volumen mínimo o reintentá.")
    st.stop()

df = pd.DataFrame(filas)
orden = {"COMPLETA": 0, "Estructura + MACD": 1, "Estructura + RSI": 2, "Solo estructura": 3, "Sin confluencia": 4}
df = (df.assign(_o=df["Confluencia"].map(orden), _p=df["Puntaje"].abs())
      .sort_values(["_o", "_p", "Volumen (M)"], ascending=[True, False, False]).drop(columns=["_o", "_p"]))

k = st.columns(5)
k[0].metric("Criptos analizadas", len(df))
k[1].metric("LONG completa", int(((df["Lado"] == "LONG") & (df["Confluencia"] == "COMPLETA")).sum()))
k[2].metric("SHORT completa", int(((df["Lado"] == "SHORT") & (df["Confluencia"] == "COMPLETA")).sum()))
k[3].metric("En zona a favor", int((df["Zona a favor"] == "⭐").sum()))
k[4].metric("Mercado", fuente)
st.caption("Datos de las " + pd.Timestamp(ahora, unit="ms", tz="America/Argentina/Buenos_Aires").strftime("%d/%m/%Y %H:%M")
           + " (hora argentina)")

f = st.columns([1, 2, 1, 1])
lado = f[0].selectbox("Lado", ["Todos", "LONG", "SHORT"])
niveles = f[1].multiselect("Confluencia", list(orden), default=list(orden)[:4])
solo_zona = f[2].checkbox("Solo en zona a favor")
texto = f[3].text_input("Buscar cripto").strip().upper()
ver = df[df["Confluencia"].isin(niveles)]
if lado != "Todos":
    ver = ver[ver["Lado"] == lado]
if solo_zona:
    ver = ver[ver["Zona a favor"] == "⭐"]
if texto:
    ver = df[df["Cripto"].str.contains(texto, regex=False)]

st.dataframe(ver, hide_index=True, height=560, column_config={
    "Cripto": st.column_config.TextColumn(pinned=True),
    "Precio": st.column_config.NumberColumn(format="%.8g"),
    "24h %": st.column_config.NumberColumn(format="%.2f"),
    "Volumen (M)": st.column_config.NumberColumn(format="%.1f"),
    "Puntaje": st.column_config.NumberColumn(help="Suma de estructura, MACD y RSI en todas las temporalidades. "
                                                  "Positivo = alcista, negativo = bajista."),
})

archivo = io.BytesIO()
palabras = ver.copy()
for col in palabras.select_dtypes(exclude="number"):
    for a, b in (("🟢", "Alcista"), ("🔴", "Bajista"), ("⚪", "Neutral"), ("⭐", "SI")):
        palabras[col] = palabras[col].str.replace(a, b, regex=False)
palabras.to_excel(archivo, index=False, sheet_name="Confluencia")
st.download_button("⬇️ Descargar Excel", archivo.getvalue(), "confluencia_binance.xlsx")

st.subheader("Detalle por cripto")
elegida = st.selectbox("Cripto", list(ver["Cripto"]) or list(df["Cripto"]))
precio, res = detalle[elegida]
zonas = [{"Temporalidad": tf, "Tipo": "Resistencia" if z[0] == 1 else "Soporte", "Zona": z[3],
          "Desde": z[2], "Hasta": z[1],
          "Distancia %": 0.0 if z[2] <= precio <= z[1] else ((z[2] if precio < z[2] else z[1]) / precio - 1) * 100}
         for tf in activas for z in res[tf]["est"][1] if not math.isnan(z[1] + z[2])]
if zonas:
    st.write(f"Precio: **{precio:.8g}**. Zonas activas, de la más cercana a la más lejana:")
    st.dataframe(pd.DataFrame(zonas).sort_values("Distancia %", key=abs), hide_index=True, column_config={
        "Desde": st.column_config.NumberColumn(format="%.8g"),
        "Hasta": st.column_config.NumberColumn(format="%.8g"),
        "Distancia %": st.column_config.NumberColumn(format="%.2f")})
else:
    st.write("No tiene zonas activas en las temporalidades elegidas.")

with st.expander("Cómo leerlo"):
    st.markdown("""
- **Estructura:** 🟢 máximos y mínimos ascendentes, 🔴 descendentes, ⚪ lateral.
- **MACD:** 🟢 histograma sobre 0, 🔴 bajo 0. *Fuerte* = se aleja de 0. *Débil* = se acerca a 0.
- **RSI:** 🟢 sobre 50, 🔴 bajo 50. *Fuerte* = se aleja del 50 en esa vela.
- **COMPLETA:** estructura, MACD y RSI apuntan para el mismo lado.
- **⭐ Zona a favor:** confluencia alcista con precio en soporte, o bajista con precio en resistencia.
- Más coincidencias no garantizan ganancia: MACD y RSI salen del mismo precio.
""")
