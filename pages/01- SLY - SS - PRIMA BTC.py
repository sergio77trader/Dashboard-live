//@version=6
// PRIMA DE COINBASE - RESTO DE LAS CRIPTOMONEDAS. Solo largo, sin apalancar.
// Usar en un par contra USDT de Binance (por ejemplo BINANCE:ETHUSDT), gráfico de 1 día (1D).
// La moneda se detecta sola: compara COINBASE:XXXUSD con BINANCE:XXXUSDT, corregido por el valor de USDT.
// La señal se calcula al cierre del día y la operación se hace en la apertura siguiente.
// Herramienta de estudio. No es recomendación de inversión.
strategy("Prima de Coinbase - Altcoins", shorttitle="Prima ALT", overlay=false, initial_capital=1000, default_qty_type=strategy.percent_of_equity, default_qty_value=100, commission_type=strategy.commission.percent, commission_value=0.1, pyramiding=0, margin_long=100, calc_on_every_tick=false)

// ---------- Configuración ----------
string C_BTM = "Prima de BTC + tendencia de BTC"
string C_BT  = "Prima de BTC"
string C_PRO = "Prima de la moneda"
string C_PRM = "Prima de la moneda + su tendencia"
string C_AMB = "Las dos primas"
string C_TEN = "Solo tendencia de la moneda (control)"
string P_ETF = "Desde los ETF (marzo 2024 a hoy)"
string P_PRE = "Antes de los ETF (junio 2021 a enero 2024)"
string P_TOD = "Todo (junio 2021 a hoy)"

string cfg = input.string(C_BTM, "Configuración", options=[C_BTM, C_BT, C_PRO, C_PRM, C_AMB, C_TEN], group="1. Elegí acá")
string per = input.string(P_TOD, "Período a probar", options=[P_ETF, P_PRE, P_TOD], group="1. Elegí acá")
int n        = input.int(10, "Días de promedio de la prima", minval=1, maxval=100, group="2. Ajustes")
int tendDias = input.int(200, "Días del promedio de tendencia", minval=20, maxval=400, group="2. Ajustes")

if not (timeframe.isdaily and timeframe.multiplier == 1)
    runtime.error("Poné el gráfico en 1 día (1D).")
if syminfo.type != "crypto"
    runtime.error("Usalo en una criptomoneda, por ejemplo BINANCE:ETHUSDT.")

bool usaPropia = cfg == C_PRO or cfg == C_PRM or cfg == C_AMB
bool usaBTC    = cfg == C_BTM or cfg == C_BT or cfg == C_AMB
bool usaTend   = cfg == C_PRM or cfg == C_TEN
bool usaTendB  = cfg == C_BTM

int desde = per == P_ETF ? timestamp("01 Mar 2024 00:00 +0000") : timestamp("01 Jun 2021 00:00 +0000")
int hasta = per == P_PRE ? timestamp("11 Jan 2024 00:00 +0000") : timestamp("01 Jan 2035 00:00 +0000")
bool enFecha = time >= desde and time < hasta

// ---------- Datos ----------
string base = syminfo.basecurrency
float us  = request.security("COINBASE:USDTUSD", "D", close)
float cbA = request.security("COINBASE:" + base + "USD", "D", close, ignore_invalid_symbol=true)
float bnA = request.security("BINANCE:" + base + "USDT", "D", close, ignore_invalid_symbol=true)
float cbB = request.security("COINBASE:BTCUSD", "D", close)
float bnB = request.security("BINANCE:BTCUSDT", "D", close)

float primaA = (cbA / (bnA * us) - 1) * 100
float primaB = (cbB / (bnB * us) - 1) * 100
float pmA    = ta.sma(primaA, n)
float pmB    = ta.sma(primaB, n)
float mediaT = ta.sma(close, tendDias)
bool alcista = close > mediaT
float mediaB = request.security("BINANCE:BTCUSDT", "D", ta.sma(close, tendDias))
bool btcAlc  = bnB > mediaB

if barstate.islastconfirmedhistory and usaPropia and na(primaA)
    runtime.error("Esta moneda no tiene par en dólares en Coinbase o contra USDT en Binance. Elegí 'Prima de BTC' o probá otra.")

// Se espera a tener datos de lo que usa la configuración elegida
bool hayDatos = (not usaPropia or not na(pmA)) and (not usaBTC or not na(pmB)) and (not usaTend or not na(mediaT)) and (not usaTendB or not na(mediaB))
bool senal = hayDatos and (not usaPropia or pmA > 0) and (not usaBTC or pmB > 0) and (not usaTend or alcista) and (not usaTendB or btcAlc)

// ---------- Operaciones ----------
// Tamaño fijo: todo el capital, sin apalancar (no depende de la pestaña Propiedades). 0,5% de margen para comisión y apertura.
float cantidad = math.max(strategy.equity, 0) * 0.995 / close
if enFecha and senal and strategy.position_size == 0 and cantidad > 0
    strategy.entry("Compra", strategy.long, qty=cantidad, alert_message="Señal de estar en la moneda")
if strategy.position_size > 0 and (not senal or not enFecha)
    string motivo = not enFecha ? "Fin del período" : usaTend and not alcista ? "Bajo la media" : usaTendB and not btcAlc ? "BTC bajo la media" : usaBTC and not (pmB > 0) ? "Prima BTC negativa" : "Prima negativa"
    strategy.close("Compra", comment=motivo, alert_message="Señal de salir de la moneda")

// ---------- Comparación con mantener (desde el primer día con datos) ----------
var float bh0 = na
var float bhU = na
var float bhPk = na
var float bhDD = 0.0
var float eqPk = na
var float eqDD = 0.0
if enFecha and hayDatos
    if na(bh0)
        bh0 := close
    bhU := close / bh0
    bhPk := na(bhPk) ? bhU : math.max(bhPk, bhU)
    bhDD := math.min(bhDD, bhU / bhPk - 1)
    eqPk := na(eqPk) ? strategy.equity : math.max(eqPk, strategy.equity)
    eqDD := math.min(eqDD, strategy.equity / eqPk - 1)

// ---------- Dibujo ----------
plot(pmA, "Prima de la moneda (%)", color=pmA > 0 ? color.teal : color.red, linewidth=2)
plot(pmB, "Prima de BTC (%)", color=color.orange, linewidth=1)
hline(0, "Cero", color=color.gray)
plot(usaTend ? mediaT : na, "Promedio de tendencia", color=color.orange, linewidth=2, force_overlay=true)
bgcolor(enFecha and strategy.position_size > 0 ? color.new(color.teal, 88) : na, title="Dentro", force_overlay=true)

var table t = table.new(position.top_right, 3, 9, bgcolor=color.new(color.black, 15), border_width=1, border_color=color.new(color.gray, 60), force_overlay=true)
fila(int r, string a, string b, string c, color col) =>
    table.cell(t, 0, r, a, text_color=color.white, text_halign=text.align_left, text_size=size.small)
    table.cell(t, 1, r, b, text_color=col, text_size=size.small)
    table.cell(t, 2, r, c, text_color=color.silver, text_size=size.small)
if barstate.islastconfirmedhistory or barstate.islast
    fila(0, base + " - " + cfg, "Estrategia", "Mantener", color.white)
    fila(1, "Resultado", str.tostring((strategy.equity / strategy.initial_capital - 1) * 100, "0.0") + "%", str.tostring((bhU - 1) * 100, "0.0") + "%", color.aqua)
    fila(2, "Peor caída (cierres)", str.tostring(eqDD * 100, "0.0") + "%", str.tostring(bhDD * 100, "0.0") + "%", color.aqua)
    fila(3, "Operaciones cerradas", str.tostring(strategy.closedtrades), "", color.aqua)
    fila(4, "Prima de " + base, na(pmA) ? "sin dato" : str.tostring(pmA, "0.0000") + "%", usaPropia ? "se usa" : "solo informa", pmA > 0 ? color.lime : color.red)
    fila(5, "Prima de BTC", str.tostring(pmB, "0.0000") + "%", usaBTC ? "se usa" : "solo informa", pmB > 0 ? color.lime : color.red)
    fila(6, "Precio vs promedio " + str.tostring(tendDias) + "d", alcista ? "Arriba" : "Abajo", usaTend ? "se usa" : "solo informa", alcista ? color.lime : color.red)
    fila(7, "BTC vs promedio " + str.tostring(tendDias) + "d", btcAlc ? "Arriba" : "Abajo", usaTendB ? "se usa" : "solo informa", btcAlc ? color.lime : color.red)
    fila(8, "Señal", senal ? "Positiva" : "Negativa", "", senal ? color.lime : color.red)

