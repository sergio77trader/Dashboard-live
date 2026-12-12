# -*- coding: utf-8 -*-
"""
SLY · LABORATORIO H4 · MOMENTUM ENTRE ETFs (sectores, países y clases de activo) · mensual

Pregunta: ¿el momentum funciona fuera de tu lista de acciones? Los ETFs casi no tienen sesgo de supervivencia
(no «desaparecen» las perdedoras como en una lista de acciones de hoy) y tienen costos bajos.

H4  : cada fin de mes se eligen los 3 ETFs con mayor retorno de los últimos 12 meses sin contar el último (12-1),
      igual peso. Si el retorno 12-1 de uno es negativo, ese tercio va a SHY (letras del Tesoro de corto plazo).
Referencias: SPY comprar y mantener · EW de todos los ETFs · 60/40 (SPY/TLT) · diagnóstico: top-3 sin filtro y bottom-3.
Períodos: DISEÑO ≤ 2017 · VALIDACIÓN 2018–2023 · RESERVADO ≥ 2024 (oculto: usalo UNA sola vez).
Datos: yfinance, precios ajustados (incluye dividendos). Informativo, no es recomendación de inversión.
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

st.set_page_config(page_title="SLY · H4 Momentum ETFs", layout="wide")

ETFS = {
    "EE.UU. sectores": ["XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB"],
    "EE.UU. índices": ["SPY", "QQQ", "IWM", "MDY"],
    "Países/regiones": ["EFA", "EEM", "EWJ", "EWZ", "EWG", "EWU", "EWC", "EWA", "EWH", "EWS", "EWY", "EWT", "EWW", "FXI", "VGK"],
    "Bonos": ["TLT", "IEF", "LQD", "TIP", "HYG", "EMB"],
    "Reales": ["GLD", "SLV", "DBC", "VNQ", "IYR"],
    "Efectivo": ["SHY"],
}
ALL = [t for g in ETFS.values() for t in g]
CASH = "SHY"
K = 3
MIN_ELIG = 10
PCFG = {"Diseño (≤2017)": (None, "2017-12-31"), "Validación (2018–2023)": ("2018-01-01", "2023-12-31"),
        "Reservado (≥2024)": ("2024-01-01", None)}
N_TESTS_PREV = 13     # ciclo 1 (9) + ciclo 2 (4); ver bitácora
CHUNK = 40


# ---------- datos ----------
def demo_series(seed, n):
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0003, 0.011, n)
    ix = pd.bdate_range(end=pd.Timestamp(dt.date.today()), periods=n)
    return pd.Series(100 * np.exp(np.cumsum(r)), index=ix)


def download(tickers, period, demo):
    out, fails = {}, []
    if demo:
        for t in tickers:
            out[t] = demo_series(zlib.crc32(t.encode()), 5200 + (zlib.crc32(t.encode()) % 800))
        return out, fails
    if yf is None:
        return out, list(tickers)
    for k in range(0, len(tickers), CHUNK):
        part = tickers[k:k + CHUNK]
        try:
            raw = yf.download(part, period=period, interval="1d", auto_adjust=True, group_by="ticker", threads=True, progress=False)
        except Exception:
            raw = None
        for t in part:
            try:
                x = (raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw)["Close"].dropna()
                x.index = pd.DatetimeIndex(x.index).tz_localize(None)
                if len(x) < 300:
                    raise ValueError
                out[t] = x.astype(float)
            except Exception:
                fails.append(t)
    return out, fails


def month_panel(closes, today=None):
    cols = {}
    for t, s in closes.items():
        cols[t] = s.groupby(s.index.to_period("M")).last()
    Pm = pd.DataFrame(cols).sort_index()
    cur = pd.Period(pd.Timestamp(today or dt.date.today()), "M")
    # el mes en curso no está cerrado: se descarta
    return Pm[Pm.index < cur]


# ---------- estrategias (retornos mensuales, PeriodIndex) ----------
def spy_returns(Pm):
    return (Pm["SPY"] / Pm["SPY"].shift(1) - 1).dropna()


def sixty_forty(Pm):
    r = Pm[["SPY", "TLT"]] / Pm[["SPY", "TLT"]].shift(1) - 1
    return (0.6 * r["SPY"] + 0.4 * r["TLT"]).dropna()


def scores(Pm):
    return Pm.shift(1) / Pm.shift(12) - 1


def pick_weights(s, k=K, abs_filter=True, side="top"):
    """s: serie de retornos 12-1 de los ETFs elegibles. Devuelve dict ticker->peso (incluye SHY si hay filtro absoluto)."""
    sel = s.nlargest(k) if side == "top" else s.nsmallest(k)
    w = {}
    for t, v in sel.items():
        tgt = CASH if (abs_filter and not v > 0) else t
        w[tgt] = w.get(tgt, 0.0) + 1.0 / len(sel)
    return w


def h4_returns(Pm, comm, k=K, abs_filter=True, side="top", min_elig=MIN_ELIG):
    c = comm / 100.0
    sc = scores(Pm)
    nxt = Pm.shift(-1) / Pm - 1
    risk = [t for t in Pm.columns if t != CASH]
    rets, turn, prev = {}, {}, {}
    for i in range(12, len(Pm) - 1):
        d = Pm.index[i]
        s = sc.iloc[i][risk].dropna()
        s = s[Pm.iloc[i][s.index].notna()]
        if len(s) < min_elig or np.isnan(Pm[CASH].iloc[i]):
            continue
        w = pick_weights(s, k, abs_filter, side)
        tn = sum(abs(w.get(t, 0.0) - prev.get(t, 0.0)) for t in set(w) | set(prev))
        r = sum(wt * (0.0 if np.isnan(nxt.iloc[i][t]) else nxt.iloc[i][t]) for t, wt in w.items())
        rets[Pm.index[i + 1]] = r - c * tn
        turn[Pm.index[i + 1]] = tn
        prev = w
    return pd.Series(rets), pd.Series(turn)


def ew_returns(Pm, min_elig=MIN_ELIG):
    sc = scores(Pm)
    nxt = Pm.shift(-1) / Pm - 1
    risk = [t for t in Pm.columns if t != CASH]
    out = {}
    for i in range(12, len(Pm) - 1):
        s = sc.iloc[i][risk].dropna()
        s = s[Pm.iloc[i][s.index].notna()]
        if len(s) < min_elig or np.isnan(Pm[CASH].iloc[i]):
            continue
        out[Pm.index[i + 1]] = nxt.iloc[i][s.index].fillna(0).mean()
    return pd.Series(out)


def current_selection(Pm, k=K):
    sc = scores(Pm)
    risk = [t for t in Pm.columns if t != CASH]
    s = sc.iloc[-1][risk].dropna()
    s = s[Pm.iloc[-1][s.index].notna()].sort_values(ascending=False)
    return Pm.index[-1], s, pick_weights(s, k, True, "top")


# ---------- estadística ----------
def stats_m(r, bench=None, ew=None):
    r = r.dropna()
    if len(r) < 12:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / 12.0
    dd = (eq / eq.cummax().clip(lower=1.0) - 1).min() * 100
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    vol = r.std() * np.sqrt(12) * 100
    out = {"Retorno anual %": cagr, "Drawdown máx. %": dd, "Volat. anual %": vol,
           "Retorno/Volat.": (r.mean() * 12 * 100) / vol if vol > 0 else np.nan,
           "Calmar": cagr / abs(dd) if dd < 0 else np.nan, "Meses": len(r)}
    for key, b in (("SPY", bench), ("EW", ew)):
        if b is not None:
            ex = (r - b.reindex(r.index)).dropna()
            if len(ex) > 12 and ex.std() > 0:
                out[f"t exceso vs {key}"] = ex.mean() / (ex.std() / np.sqrt(len(ex)))
    return out


def cut(r, per, start):
    a, b = PCFG[per]
    lo = max(pd.Period(pd.Timestamp(a), "M") if a else start, start)
    s = r[r.index >= lo]
    return s[s.index <= pd.Period(b, "M")] if b else s


def show_df(df, **kw):
    try:
        st.dataframe(df, width="stretch", **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, **kw)


NUMF = ["Retorno anual %", "Drawdown máx. %", "Volat. anual %", "Retorno/Volat.", "Calmar", "t exceso vs SPY", "t exceso vs EW", "Rotación mensual"]


def main():
    st.title("SLY · H4 · Momentum entre ETFs (mensual)")
    st.caption("Sectores, países y clases de activo · top-3 por momentum 12-1 con filtro absoluto (SHY como efectivo)")
    ss = st.session_state
    ss.setdefault("closes", {})
    ss.setdefault("fails", [])
    with st.sidebar:
        period = st.selectbox("Historial a bajar", ["max", "25y", "20y"], index=0)
        demo = st.checkbox("Modo demo (datos sintéticos)", value=(yf is None))
        comm = st.checkbox("Descontar costo 0,1% por operación", value=True)
        unlock = st.checkbox("🔓 Mostrar período RESERVADO", value=False, help="Solo UNA vez, al final.")
    c1, c2 = st.columns(2)
    if c1.button("⬇ Descargar ETFs"):
        data, f = download(ALL, period, demo)
        ss.closes, ss.fails = data, f
    if c2.button("🗑 Reiniciar"):
        ss.closes, ss.fails = {}, []
        st.rerun()
    if not ss.closes:
        st.info("Tocá «Descargar ETFs» (≈45 tickers, una sola tanda).")
        return
    st.write(f"{len(ss.closes)} ETFs con datos · sin datos: {', '.join(ss.fails) if ss.fails else 'ninguno'}")
    if "SPY" not in ss.closes or CASH not in ss.closes or "TLT" not in ss.closes:
        st.error("Faltan SPY, SHY o TLT: no se puede continuar.")
        return
    Pm = month_panel(ss.closes)
    c_ = 0.1 if comm else 0.0
    R = {"SPY comprar y mantener": spy_returns(Pm), "60/40 (SPY/TLT, referencia)": sixty_forty(Pm)}
    ew = ew_returns(Pm)
    R["EW · todos los ETFs (referencia)"] = ew
    h4, turn = h4_returns(Pm, c_)
    R["H4 · Top-3 momentum 12-1 con filtro absoluto"] = h4
    nof, turn_nof = h4_returns(Pm, c_, abs_filter=False)
    R["Diagnóstico · Top-3 sin filtro absoluto"] = nof
    bot, _ = h4_returns(Pm, c_, abs_filter=False, side="bottom")
    R["Diagnóstico · Bottom-3 (peores)"] = bot
    start = max(s.index[0] for s in R.values() if len(s))
    pers = [p for p in PCFG if unlock or not p.startswith("Reservado")]
    spy_r = R["SPY comprar y mantener"]
    rows, curves = [], {}
    for per in pers:
        for name, r in R.items():
            rc = cut(r, per, start)
            if len(rc) < 24:
                continue
            ref = name.startswith(("SPY", "60/40", "EW"))
            row = {"Período": per, "Estrategia": name,
                   **stats_m(rc, None if name.startswith("SPY") else spy_r, None if ref else ew)}
            if name.startswith("H4"):
                row["Rotación mensual"] = float(turn.reindex(rc.index).mean())
            if "sin filtro" in name:
                row["Rotación mensual"] = float(turn_nof.reindex(rc.index).mean())
            rows.append(row)
            curves[(per, name)] = (1 + rc).cumprod()
    st.write(f"Ventana común desde **{start.strftime('%Y-%m')}** · {len(Pm.columns)} ETFs · hipótesis nuevas en este ciclo: **1** (H4) · "
             f"pruebas acumuladas: **{N_TESTS_PREV + 1}**")
    if not unlock:
        st.info("🔒 El período RESERVADO está oculto. Elegí primero con Diseño y Validación.")
    if rows:
        tb = pd.DataFrame(rows)
        show_df(tb, hide_index=True, column_config={c: st.column_config.NumberColumn(format="%.2f") for c in NUMF})
        st.download_button("⬇ CSV", tb.to_csv(index=False).encode("utf-8-sig"), "sly_h4_etf.csv", "text/csv")
        for per in pers:
            cs = {nm: curves[(p_, nm)] for (p_, nm) in curves if p_ == per}
            if cs:
                st.caption(f"Crecimiento de 1 USD (escala logarítmica) · {per}")
                df_c = pd.DataFrame({k: v.rename(lambda p: p.to_timestamp()) for k, v in cs.items()})
                try:
                    import altair as alt
                    lg = df_c.reset_index()
                    lg = lg.rename(columns={lg.columns[0]: "Fecha"}).melt("Fecha", var_name="Estrategia", value_name="Capital")
                    st.altair_chart(alt.Chart(lg).mark_line().encode(
                        x=alt.X("Fecha:T", title=None), y=alt.Y("Capital:Q", scale=alt.Scale(type="log"), title="Capital (log)"),
                        color="Estrategia:N"), use_container_width=True)
                except Exception:
                    st.line_chart(np.log10(df_c))
    mes, s, w = current_selection(Pm)
    st.subheader(f"Selección vigente al cierre de {mes}")
    sel = pd.DataFrame({"ETF": s.index, "Momentum 12-1 %": (s.values * 100)})
    sel["Peso en H4 %"] = [w.get(t, 0.0) * 100 for t in sel["ETF"]]
    if CASH in w:
        sel = pd.concat([sel, pd.DataFrame([{"ETF": f"{CASH} (efectivo)", "Momentum 12-1 %": np.nan, "Peso en H4 %": w[CASH] * 100}])])
    show_df(sel.head(12), hide_index=True)
    st.caption("Es el resultado mecánico de la regla en el último cierre mensual, no una recomendación.")
    st.markdown("""
**Criterio de éxito (fijado antes de mirar):** H4 pasa solo si en Diseño **y** Validación (a) supera a SPY **y** al 60/40 en retorno por unidad de riesgo, (b) `t exceso vs EW` y `vs SPY` son
claramente mayores que 2 (mejor ≥ 3 por la cantidad de pruebas) y (c) el diagnóstico respalda la idea: el top-3 rinde más que el bottom-3 en ambos períodos.
Después, y una sola vez, el Reservado.

**Límites.** Hay ~35 ETFs elegibles, no cientos: pocas posiciones y mucho ruido en 6 años de validación · los ETFs de países o sectores que hoy existen también son una lista de sobrevivientes, pero el sesgo es mucho menor que en acciones sueltas ·
el filtro absoluto (>0) y K=3 son valores convencionales fijados de antemano, no optimizados · estadística mensual (no ve el drawdown intramensual) · sin impuestos ni tipo de cambio ARS ·
informativo, no es recomendación de inversión.
""")


if __name__ == "__main__":
    main()
