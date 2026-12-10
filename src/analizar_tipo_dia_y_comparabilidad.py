"""Explora el calendario por tipo de día y audita la comparabilidad temporal.

PROP-005: los recuentos por tipo de día incluyen todos los días del calendario como
denominador, también los días sin accidentes; no son tasas de riesgo vial.
PROP-006: describe si el salto de recuentos coincide con cambios de esquema y unidad.
No puede identificar por sí solo si la diferencia es una tendencia real o de captura.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from calendar import monthrange
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "reports" / "calendario_comparabilidad"
OUT.mkdir(parents=True, exist_ok=True)
ACCIDENTES = DATA / "accidentes_combinados_calendario.csv"
CALENDARIO = DATA / "300082-1-calendario_laboral-csv.csv"
BREAK_YEAR = 2019
DAY_ORDER = ["laborable", "festivo", "sabado", "domingo"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def norm_category(value: object) -> str:
    if pd.isna(value):
        return "SIN DATO"
    text = str(value).strip().upper()
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text)


def date_and_schema(df: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    old = df["FECHA"].fillna("").astype(str).str.strip().ne("")
    date_text = df["FECHA"].where(old, df["fecha"])
    dates = pd.to_datetime(date_text, dayfirst=True, errors="coerce").dt.normalize()
    expediente = df["Nº PARTE"].where(old, df["num_expediente"]).fillna("").astype(str).str.strip()
    schema = pd.Series(np.where(old, "2010-2018", "2019+"), index=df.index)
    return dates, expediente, schema


def main() -> None:
    columns = [
        "fecha", "FECHA", "num_expediente", "Nº PARTE", "archivo_origen",
        "tipo_persona", "TIPO PERSONA", "tipo_vehiculo", "Tipo Vehiculo",
        "rango_edad", "Tramo Edad", "sexo", "SEXO", "tipo_accidente", "TIPO ACCIDENTE",
        "es_festivo", "tipo_dia_calendario",
    ]
    df = pd.read_csv(ACCIDENTES, sep=";", encoding="utf-8-sig", dtype=str, usecols=columns, low_memory=False)
    dates, expediente, schema = date_and_schema(df)
    if dates.isna().any() or expediente.eq("").any():
        raise ValueError("Hay fechas o claves vacías/no parseables; no se continúa con la comparación.")
    year = dates.dt.year
    df["_fecha"] = dates
    df["_expediente"] = expediente
    df["_schema"] = schema
    df["_year"] = year

    # Group person rows by accident expediente, then compare the groups by year.
    yearly = df.groupby("_year").agg(
        esquema=("_schema", "first"),
        filas_persona=("_expediente", "size"),
        accidentes=("_expediente", "nunique"),
        dias_con_registros=("_fecha", "nunique"),
        fecha_min=("_fecha", "min"),
        fecha_max=("_fecha", "max"),
        ficheros_origen=("archivo_origen", "nunique"),
    ).reset_index(names="anio")
    yearly["dias_anio"] = yearly["anio"].map(lambda y: 366 if pd.Timestamp(int(y), 12, 31).is_leap_year else 365)
    yearly["porcentaje_dias_con_registros"] = 100 * yearly["dias_con_registros"] / yearly["dias_anio"]
    yearly["filas_por_accidente"] = yearly["filas_persona"] / yearly["accidentes"]
    yearly["accidentes_por_dia_natural"] = yearly["accidentes"] / yearly["dias_anio"]
    yearly["filas_por_dia_natural"] = yearly["filas_persona"] / yearly["dias_anio"]
    yearly["fecha_min"] = yearly["fecha_min"].dt.strftime("%Y-%m-%d")
    yearly["fecha_max"] = yearly["fecha_max"].dt.strftime("%Y-%m-%d")
    yearly.to_csv(OUT / "auditoria_anual_comparabilidad.csv", index=False, encoding="utf-8-sig")

    periods = []
    for name, lo, hi in [("2010-2018", 2010, 2018), ("2019-2025", 2019, 2025)]:
        block = yearly[yearly["anio"].between(lo, hi)]
        periods.append({
            "periodo": name,
            "anios_completos": len(block),
            "media_accidentes_anuales": block.accidentes.mean(),
            "media_filas_persona_anuales": block.filas_persona.mean(),
            "media_filas_por_accidente": block.filas_por_accidente.mean(),
            "media_dias_con_registros_pct": block.porcentaje_dias_con_registros.mean(),
            "media_ficheros_origen_anuales": block.ficheros_origen.mean(),
        })
    period_summary = pd.DataFrame(periods)
    for column in ["media_accidentes_anuales", "media_filas_persona_anuales", "media_filas_por_accidente"]:
        period_summary[f"cambio_pct_{column}"] = np.nan
        period_summary.loc[1, f"cambio_pct_{column}"] = (
            period_summary.loc[1, column] / period_summary.loc[0, column] - 1
        ) * 100
    period_summary.to_csv(OUT / "resumen_periodos_comparabilidad.csv", index=False, encoding="utf-8-sig")

    # Monthly count and calendar-day denominators help distinguish partial years and seasonality.
    df["mes"] = dates.dt.month
    monthly = df.groupby(["_year", "mes"]).agg(
        filas_persona=("_expediente", "size"),
        accidentes=("_expediente", "nunique"),
        dias_con_registros=("_fecha", "nunique"),
    ).reset_index().rename(columns={"_year": "anio"})
    monthly["dias_calendario_mes"] = monthly.apply(lambda r: monthrange(int(r.anio), int(r.mes))[1], axis=1)
    if monthly.loc[monthly.anio.eq(2026), "mes"].max() == 8:
        monthly.loc[(monthly.anio.eq(2026)) & (monthly.mes.eq(8)), "dias_calendario_mes"] = 31
    monthly["accidentes_por_dia_calendario"] = monthly.accidentes / monthly.dias_calendario_mes
    monthly["filas_por_dia_calendario"] = monthly.filas_persona / monthly.dias_calendario_mes
    monthly.to_csv(OUT / "accidentes_por_mes.csv", index=False, encoding="utf-8-sig")

    # Person-role profile checks whether the two file structures contain comparable rows.
    old = schema.eq("2010-2018")
    role_raw = df["TIPO PERSONA"].where(old, df["tipo_persona"])
    role_norm = role_raw.map(norm_category)
    role_norm = role_norm.replace({"VIAJERO": "PASAJERO", "PEATON (ATROPELLO SC)": "PEATON_ATROPELLO_SC"})
    role_table = pd.DataFrame({"periodo": np.where(old, "2010-2018", "2019-2025"), "categoria": role_norm, "expediente": expediente})
    role_table = role_table[~role_table.periodo.eq("2019-2025") | year.le(2025)]
    role_summary = role_table.groupby(["periodo", "categoria"]).agg(
        filas_persona=("expediente", "size"), accidentes_en_grupo=("expediente", "nunique")
    ).reset_index()
    role_summary["porcentaje_filas"] = 100 * role_summary.filas_persona / role_summary.groupby("periodo").filas_persona.transform("sum")
    role_summary.to_csv(OUT / "composicion_tipo_persona.csv", index=False, encoding="utf-8-sig")

    # PROP-005: full calendar includes zero-accident days; 2016-02-29 absent from its source,
    # therefore excluded transparently rather than imputed.
    calendar = pd.read_csv(CALENDARIO, sep=None, engine="python", encoding="utf-8-sig", dtype=str)
    calendar["fecha"] = pd.to_datetime(calendar["Dia"], dayfirst=True, errors="coerce").dt.normalize()
    calendar = calendar.dropna(subset=["fecha"]).copy()
    category_col = "laborable / festivo / domingo festivo"
    calendar["tipo_dia"] = calendar[category_col].astype(str).str.strip().str.lower()
    accident_keys_by_date = df[["_fecha", "_expediente"]].drop_duplicates()
    daily_accidents = accident_keys_by_date.groupby("_fecha").size().rename("accidentes").rename_axis("fecha").reset_index()
    daily = calendar[["fecha", "tipo_dia"]].merge(daily_accidents, on="fecha", how="left", validate="one_to_one")
    daily["accidentes"] = daily["accidentes"].fillna(0).astype(int)
    daily = daily[(daily.fecha >= pd.Timestamp("2013-01-01")) & (daily.fecha <= dates.max())].copy()
    daily["anio"] = daily.fecha.dt.year
    daily["mes"] = daily.fecha.dt.month
    daily["periodo"] = np.select(
        [daily.anio.between(2013, 2018), daily.anio.between(2019, 2025), daily.anio.eq(2026)],
        ["2013-2018", "2019-2025", "2026 (ene-ago)"], default="Fuera de alcance"
    )
    daily = daily[daily.periodo.ne("Fuera de alcance") & daily.tipo_dia.isin(DAY_ORDER)]

    by_year_type = daily.groupby(["anio", "tipo_dia"], observed=True).agg(
        dias_calendario=("fecha", "size"), dias_con_accidentes=("accidentes", lambda s: int((s > 0).sum())),
        accidentes=("accidentes", "sum"), media_accidentes_por_dia=("accidentes", "mean"),
        mediana_accidentes_por_dia=("accidentes", "median"), max_accidentes_en_dia=("accidentes", "max"),
    ).reset_index()
    by_year_type.to_csv(OUT / "accidentes_por_anio_y_tipo_dia.csv", index=False, encoding="utf-8-sig")

    summary_type = daily.groupby(["periodo", "tipo_dia"], observed=True).agg(
        dias_calendario=("fecha", "size"), dias_con_accidentes=("accidentes", lambda s: int((s > 0).sum())),
        accidentes=("accidentes", "sum"), media_accidentes_por_dia=("accidentes", "mean"),
        mediana_accidentes_por_dia=("accidentes", "median"), max_accidentes_en_dia=("accidentes", "max"),
    ).reset_index()
    summary_type.to_csv(OUT / "resumen_tipo_dia.csv", index=False, encoding="utf-8-sig")

    monthly_type = daily.groupby(["periodo", "mes", "tipo_dia"], observed=True).agg(
        dias_calendario=("fecha", "size"), accidentes=("accidentes", "sum"),
        media_accidentes_por_dia=("accidentes", "mean"),
    ).reset_index()
    monthly_type.to_csv(OUT / "accidentes_por_mes_y_tipo_dia.csv", index=False, encoding="utf-8-sig")

    # Graphics count one accident per expedition, grouping all person rows with that key.
    years_full = yearly.copy()
    fig_year = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.12,
                             subplot_titles=("Accidentes agrupados por expediente y año", "Filas persona por año"))
    colors = ["#507da1" if int(y) < BREAK_YEAR else ("#e7b84b" if int(y) == 2026 else "#cb6c52") for y in years_full.anio]
    for row, col in [(1, "accidentes"), (2, "filas_persona")]:
        fig_year.add_trace(go.Bar(
            x=years_full.anio, y=years_full[col], marker_color=colors,
            name="Accidentes (agrupados por expediente)" if row == 1 else "Filas persona", showlegend=False,
            customdata=years_full[["dias_con_registros", "dias_anio", "filas_por_accidente"]],
            hovertemplate="Año %{x}<br>Recuento %{y:,}<br>Días con registros %{customdata[0]} / %{customdata[1]}<br>Filas por accidente %{customdata[2]:.2f}<extra></extra>"
        ), row=row, col=1)
        fig_year.add_vline(x=2018.5, line_dash="dash", line_color="#263b4d", row=row, col=1)
    fig_year.update_xaxes(title_text="Año", row=2, col=1)
    fig_year.update_yaxes(title_text="Accidentes (expedientes agrupados)", row=1, col=1)
    fig_year.update_yaxes(title_text="Filas", row=2, col=1)
    fig_year.update_layout(title="Cambio observado en 2019: esquema y clave de expediente también cambian", template="plotly_white", height=760)

    fig_ratio = go.Figure(go.Scatter(
        x=yearly.anio, y=yearly.filas_por_accidente, mode="lines+markers",
        marker_color=colors, line_color="#405d78", customdata=yearly[["filas_persona", "accidentes"]],
        hovertemplate="Año %{x}<br>Filas por accidente %{y:.2f}<br>Filas persona %{customdata[0]:,}<br>Accidentes agrupados por expediente %{customdata[1]:,}<extra></extra>"
    ))
    fig_ratio.add_vline(x=2018.5, line_dash="dash", line_color="#263b4d", annotation_text="Cambio de esquema: 2019")
    fig_ratio.update_layout(title="Filas de persona por accidente agrupado por expediente", xaxis_title="Año", yaxis_title="Filas por accidente", template="plotly_white")

    fig_monthly = go.Figure()
    for schema_name, color in [("2010-2018", "#507da1"), ("2019+", "#cb6c52")]:
        block = monthly[monthly.anio.le(2025) & monthly.anio.ge(2010)]
        if schema_name == "2010-2018":
            block = block[block.anio.le(2018)]
        else:
            block = block[block.anio.ge(2019)]
        fig_monthly.add_trace(go.Scatter(
            x=pd.to_datetime(block.assign(day=1).rename(columns={"anio": "year", "mes": "month", "day": "day"})[["year", "month", "day"]]),
            y=block.accidentes_por_dia_calendario, mode="lines+markers", name=schema_name, line_color=color,
            customdata=block[["accidentes", "filas_persona", "dias_calendario_mes"]],
            hovertemplate="%{x|%Y-%m}<br>Accidentes por día natural %{y:.1f}<br>Accidentes agrupados por expediente %{customdata[0]:,}<br>Filas persona %{customdata[1]:,}<br>Días del mes %{customdata[2]}<extra></extra>"
        ))
    fig_monthly.add_vline(x="2019-01-01", line_dash="dash", line_color="#263b4d")
    fig_monthly.update_layout(title="Evolución mensual de accidentes por día natural del mes", xaxis_title="Mes", yaxis_title="Accidentes por día natural", template="plotly_white")

    pivot = by_year_type.pivot(index="anio", columns="tipo_dia", values="media_accidentes_por_dia").reindex(columns=DAY_ORDER)
    fig_heat = go.Figure(go.Heatmap(
        z=pivot.to_numpy(), x=DAY_ORDER, y=pivot.index.astype(str), colorscale="Blues",
        colorbar_title="Accidentes/día", hovertemplate="Año %{y}<br>Tipo %{x}<br>Media de accidentes por día %{z:.1f}<extra></extra>"
    ))
    fig_heat.update_layout(title="Media diaria de accidentes agrupados por expediente y tipo de día", xaxis_title="Tipo de día del calendario", yaxis_title="Año", template="plotly_white")

    fig_type = go.Figure()
    for period, color in [("2013-2018", "#507da1"), ("2019-2025", "#cb6c52"), ("2026 (ene-ago)", "#e7b84b")]:
        block = summary_type[summary_type.periodo.eq(period)].set_index("tipo_dia").reindex(DAY_ORDER)
        fig_type.add_trace(go.Bar(
            x=DAY_ORDER, y=block.media_accidentes_por_dia, name=period, marker_color=color,
            customdata=np.column_stack([block.dias_calendario.fillna(0), block.accidentes.fillna(0)]),
            hovertemplate="%{x}<br>Accidentes por día calendario %{y:.2f}<br>Días del tipo %{customdata[0]:,.0f}<br>Accidentes sumados %{customdata[1]:,.0f}<extra></extra>"
        ))
    fig_type.update_layout(title="Comparación de tipo de día: promedio de accidentes por día natural", xaxis_title="Categoría del calendario", yaxis_title="Accidentes por día (expedientes agrupados)", barmode="group", template="plotly_white")

    fig_role = go.Figure()
    for period, color in [("2010-2018", "#507da1"), ("2019-2025", "#cb6c52")]:
        block = role_summary[role_summary.periodo.eq(period)]
        fig_role.add_trace(go.Bar(x=block.categoria, y=block.porcentaje_filas, name=period, marker_color=color,
                                  customdata=block[["filas_persona", "accidentes_en_grupo"]],
                                  hovertemplate="%{x}<br>%{y:.1f}% de filas<br>Filas persona %{customdata[0]:,}<br>Accidentes con esta categoría %{customdata[1]:,}<extra></extra>"))
    fig_role.update_layout(title="Composición de filas por tipo de persona (categorías normalizadas)", xaxis_title="Categoría", yaxis_title="Porcentaje de filas persona", barmode="group", template="plotly_white")

    figures = [fig_year, fig_ratio, fig_monthly, fig_heat, fig_type, fig_role]
    titles = ["Auditoría anual", "Filas por accidente agrupado", "Serie mensual normalizada por días del mes", "Tipo de día por año", "Comparación por periodo", "Composición de personas"]
    html = ["<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>Tipo de día y comparabilidad temporal</title><style>body{font-family:Arial,sans-serif;max-width:1500px;margin:28px auto;padding:0 20px;color:#23364a}h1{color:#173b57}.note{background:#f1f5f8;border-left:4px solid #507da1;padding:14px}</style></head><body>"]
    html.append("<h1>Calendario laboral y auditoría del cambio de esquema</h1>")
    html.append("<p class='note'>Cada accidente se cuenta como el conjunto de filas con el mismo expediente (Nº PARTE hasta 2018; num_expediente desde 2019). Sin equivalencia validada entre claves, solapamiento de fuentes o datos de exposición, las gráficas no permiten decidir si el salto refleja una tendencia real o un cambio de captura. Para tipo de día se incluyen los días calendario clasificados en el denominador; el calendario comienza en 2013 y omite el 29-02-2016.</p>")
    for i, (title, fig) in enumerate(zip(titles, figures)):
        html.append(f"<h2>{title}</h2>")
        html.append(pio.to_html(fig, full_html=False, include_plotlyjs="cdn" if i == 0 else False, config={"responsive": True}))
    html.append("</body></html>")
    (OUT / "prop005_prop006_plotly.html").write_text("\n".join(html), encoding="utf-8")

    # Compact execution evidence for reproducibility and the findings log.
    source_hash = sha256(ACCIDENTES)
    metadatos = {
        "fuente_accidentes": ACCIDENTES.name,
        "sha256_fuente_accidentes": source_hash,
        "sha256_calendario": sha256(CALENDARIO),
        "filas_fuente": int(len(df)),
        "fechas": [dates.min().strftime("%Y-%m-%d"), dates.max().strftime("%Y-%m-%d")],
        "expedientes_vacios": int(expediente.eq("").sum()),
        "fechas_invalidas": int(dates.isna().sum()),
        "tipo_dia_periodo_analizado": ["2013-01-01", dates.max().strftime("%Y-%m-%d")],
        "calendario_huecos": ["2016-02-29"],
        "registros_testigo_2010_2018": int(role_table[(role_table.periodo.eq("2010-2018")) & (role_table.categoria.eq("TESTIGO"))].shape[0]),
        "cambio_de_formato": 2019,
        "definicion_accidente": "Un grupo de filas con el mismo expediente cuenta como un accidente; Nº PARTE se usa en el esquema antiguo y num_expediente en el nuevo.",
        "interpretacion": "Descriptiva; no separa tendencia real de cambio de esquema/captura ni estima riesgo vial.",
    }
    pd.Series(metadatos).to_json(OUT / "metadatos_prop005_prop006.json", force_ascii=False, indent=2)

    print("DAY_TYPE_SUMMARY")
    print(summary_type.to_string(index=False))
    print("PERIOD_COMPARABILITY")
    print(period_summary.to_string(index=False))
    print("ANNUAL_BREAK")
    print(yearly[yearly.anio.isin([2018, 2019, 2020, 2025, 2026])].to_string(index=False))
    print("PERSON_ROLE")
    print(role_summary.to_string(index=False))
    print("METADATA", metadatos)


if __name__ == "__main__":
    main()
