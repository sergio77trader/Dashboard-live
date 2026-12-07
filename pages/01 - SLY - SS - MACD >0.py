//@version=5
indicator("SLY - MACD Momentum Alpha PRO", shorttitle="SLY_MACD_PRO", overlay=false, precision=2)

// --- PARÁMETROS INSTITUCIONALES ---
fast_len   = input.int(12, "Fast Length", group="Configuración Base")
slow_len   = input.int(26, "Slow Length", group="Configuración Base")
signal_len = input.int(9, "Signal Length", group="Configuración Base")
use_mtf    = input.bool(true, "Activar Filtro MTF Macro", group="Inercia Superior")
tf_macro   = input.timeframe("W", "Temporalidad Macro", group="Inercia Superior")

// --- MOTOR ZERO-LAG (DEMA) ---
// Función para calcular DEMA y reducir el retraso estructural
dema(src, len) =>
    e1 = ta.ema(src, len)
    e2 = ta.ema(e1, len)
    2 * e1 - e2

fast_ma = dema(close, fast_len)
slow_ma = dema(close, slow_len)
macd_line = fast_ma - slow_ma
signal_line = ta.ema(macd_line, signal_len)
hist = macd_line - signal_line

// --- LÓGICA DE DINÁMICA DE HISTOGRAMA (EL VEREDICTO) ---
// Definición de estados para el color del histograma
hist_color = hist > 0 ? (hist > hist[1] ? #00ffbb : #006b50) : (hist < hist[1] ? #ff0055 : #80002b)
// Verde brillante: Se aleja de 0 hacia arriba (Mantener)
// Verde oscuro: Se acerca a 0 desde arriba (Pierde fuerza)
// Rojo brillante: Se aleja de 0 hacia abajo (Caída fuerte)
// Rojo oscuro: Se acerca a 0 desde abajo (Recuperación/Mantener Long)

// --- PROCESAMIENTO MTF (FILTRO DE INERCIA) ---
[macd_macro, signal_macro, _] = request.security(syminfo.tickerid, tf_macro, ta.macd(close, fast_len, slow_len, signal_len))
macro_bullish = macd_macro > signal_macro

// --- RENDERIZADO DEL INDICADOR ---
// Histograma de Aceleración
plot(hist, "Histograma", color=color.new(hist_color, 20), style=plot.style_columns, linewidth=3)

// Líneas MACD y Señal
plot(macd_line, "MACD Line", color=color.new(color.white, 0), linewidth=2)
plot(signal_line, "Signal Line", color=color.new(#FFCC00, 0), linewidth=1)

// Línea de Equilibrio
hline(0, "Equilibrio", color=color.new(color.gray, 50), linestyle=hline.style_dashed)

// --- CINTA DE CONFLUENCIA MACRO (HEATMAP) ---
// Indica en una barra inferior si el MACD Semanal está a favor
plotshape(use_mtf ? 1 : na, "Macro Inercia", location=location.bottom, color=macro_bullish ? color.new(#00ffbb, 0) : color.new(#ff0055, 0), style=shape.square, size=size.tiny, title="Macro Flow")

// --- SEÑALES DE ALPHA STRIKE ---
// Alerta cuando el histograma gira y el Macro acompaña
long_alert  = ta.crossover(hist, 0) or (hist > hist[1] and hist[1] < hist[2] and hist < 0)
short_alert = ta.crossunder(hist, 0) or (hist < hist[1] and hist[1] > hist[2] and hist > 0)

plotshape(long_alert and macro_bullish, "Long Alpha", shape.triangleup, location.top, color.green, size=size.tiny)
