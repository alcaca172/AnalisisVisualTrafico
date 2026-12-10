"""Análisis descriptivo de evolución temporal y ausencia de lesividad.

Cuenta de accidentes = grupos con expediente distinto por año: `Nº PARTE` en el
esquema 2010-2018 y `num_expediente` desde 2019. Cada grupo de filas del mismo
expediente cuenta como un accidente. Es una comparación descriptiva;
los cambios de esquema/cobertura impiden atribuir diferencias al cambio de formato.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "reports" / "temporal_lesividad"
SOURCE = DATA / "accidentes_combinados.csv"
OUT.mkdir(parents=True, exist_ok=True)
BREAK_YEAR = 2019
YTD_CUTOFF = (8, 31)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_text(series: pd.Series) -> pd.Series:
    return series.fillna("Sin dato").astype(str).str.strip().replace("", "Sin dato")


def main() -> None:
    df = pd.read_csv(SOURCE, sep=";", encoding="utf-8-sig", dtype=str, low_memory=False)
    old = df["FECHA"].fillna("").str.strip().ne("")
    source_date = df["FECHA"].where(old, df["fecha"])
    dates = pd.to_datetime(source_date, dayfirst=True, errors="coerce")
    if dates.isna().any():
        raise ValueError(f"Hay {int(dates.isna().sum())} fechas inválidas; no se comparan silenciosamente.")
    expediente = df["Nº PARTE"].where(old, df["num_expediente"]).fillna("").str.strip()
    if expediente.eq("").any():
        raise ValueError(f"Hay {int(expediente.eq('').sum())} expedientes vacíos.")
    schema = pd.Series(np.where(old, "2010-2018: Nº PARTE", "2019+: num_expediente"), index=df.index)
    year = dates.dt.year

    # Check expediente/date integrity before counting one accident per expediente/year.
    key_frame = pd.DataFrame({"year": year, "expediente": expediente, "date": dates.dt.normalize(), "schema": schema})
    inconsistent = key_frame.groupby(["year", "expediente"], sort=False)["date"].nunique()
    inconsistent_keys = int((inconsistent > 1).sum())
    annual = pd.DataFrame({"year": year, "schema": schema, "expediente": expediente, "date": dates})
    annual_summary = annual.groupby("year").agg(
        registros_persona=("expediente", "size"),
        accidentes=("expediente", "nunique"),
        fecha_min=("date", "min"),
        fecha_max=("date", "max"),
    ).reset_index()
    annual_summary["es_periodo_completo"] = annual_summary["year"] < 2026
    annual_summary["dias_cubiertos_desde_1_enero"] = annual_summary.apply(
        lambda r: (pd.Timestamp(int(r.year), r.fecha_max.month, r.fecha_max.day) - pd.Timestamp(int(r.year), 1, 1)).days + 1,
        axis=1,
    )
    annual_summary["filas_por_accidente"] = annual_summary["registros_persona"] / annual_summary["accidentes"]
    annual_summary["fecha_min"] = annual_summary["fecha_min"].dt.strftime("%Y-%m-%d")
    annual_summary["fecha_max"] = annual_summary["fecha_max"].dt.strftime("%Y-%m-%d")
    annual_summary.to_csv(OUT / "accidentes_por_anio.csv", index=False, encoding="utf-8-sig")

    # Common Jan 1–Aug 31 window for every year; avoids comparing partial 2026 with full years.
    annual["month"] = dates.dt.month
    annual["day"] = dates.dt.day
    ytd_mask = (annual["month"] < YTD_CUTOFF[0]) | (
        (annual["month"] == YTD_CUTOFF[0]) & (annual["day"] <= YTD_CUTOFF[1])
    )
    ytd = annual.loc[ytd_mask].groupby("year").agg(
        registros_persona_ytd=("expediente", "size"), accidentes_ytd=("expediente", "nunique")
    ).reset_index()
    ytd.to_csv(OUT / "accidentes_enero_agosto.csv", index=False, encoding="utf-8-sig")

    full = annual_summary.loc[annual_summary["es_periodo_completo"]].copy()
    period_records = []
    for label, start, end in [("2010-2018", 2010, 2018), ("2019-2025", 2019, 2025)]:
        part = full.loc[full["year"].between(start, end)]
        period_records.append({
            "periodo": label,
            "anios_completos": len(part),
            "media_accidentes_anuales": part["accidentes"].mean(),
            "mediana_accidentes_anuales": part["accidentes"].median(),
            "min_accidentes_anuales": part["accidentes"].min(),
            "max_accidentes_anuales": part["accidentes"].max(),
            "media_registros_persona_anuales": part["registros_persona"].mean(),
            "media_filas_por_accidente": part["filas_por_accidente"].mean(),
        })
    periods = pd.DataFrame(period_records)
    before, after = periods.iloc[0], periods.iloc[1]
    periods["cambio_porcentual_media_vs_periodo_previo"] = np.nan
    periods.loc[periods.index[1], "cambio_porcentual_media_vs_periodo_previo"] = (
        after["media_accidentes_anuales"] / before["media_accidentes_anuales"] - 1
    ) * 100
    periods.to_csv(OUT / "resumen_comparacion_periodos.csv", index=False, encoding="utf-8-sig")

    # Missingness in the modern schema only. Older LESIVIDAD has distinct coded values,
    # including explicit NO ASIGNADA; do not equate those codes with blank modern values.
    modern = ~old
    les = df.loc[modern, "lesividad"].fillna("").astype(str).str.strip()
    les_missing = les.eq("")
    miss_df = pd.DataFrame({"year": year[modern], "missing": les_missing, "expediente": expediente[modern]})
    missing_annual = miss_df.groupby("year").agg(
        registros_persona=("missing", "size"),
        lesividad_ausente=("missing", "sum"),
        accidentes=("expediente", "nunique"),
    ).reset_index()
    available_by_accident = miss_df.groupby(["year", "expediente"])["missing"].agg(
        filas_accidente="size", alguna_lesividad_ausente="any", todas_lesividades_ausentes="all"
    ).reset_index()
    event_missing = available_by_accident.groupby("year").agg(
        accidentes_con_alguna_lesividad_ausente=("alguna_lesividad_ausente", "sum"),
        accidentes_con_todas_lesividades_ausentes=("todas_lesividades_ausentes", "sum"),
    ).reset_index()
    missing_annual = missing_annual.merge(event_missing, on="year", validate="one_to_one")
    missing_annual["porcentaje_lesividad_ausente_filas"] = 100 * missing_annual["lesividad_ausente"] / missing_annual["registros_persona"]
    missing_annual["porcentaje_accidentes_con_alguna_ausencia"] = 100 * missing_annual["accidentes_con_alguna_lesividad_ausente"] / missing_annual["accidentes"]
    missing_annual["porcentaje_accidentes_con_todas_ausentes"] = 100 * missing_annual["accidentes_con_todas_lesividades_ausentes"] / missing_annual["accidentes"]
    missing_annual.to_csv(OUT / "ausencia_lesividad_por_anio.csv", index=False, encoding="utf-8-sig")

    dimensions = {
        "tipo_persona": "tipo_persona",
        "sexo": "sexo",
        "rango_edad": "rango_edad",
        "tipo_vehiculo": "tipo_vehiculo",
        "estado_meteorologico": "estado_meteorológico",
        "resultado_alcohol": "positiva_alcohol",
    }
    subgroup_parts = []
    for dimension, column in dimensions.items():
        group_values = safe_text(df.loc[modern, column])
        scratch = pd.DataFrame({
            "categoria": group_values,
            "lesividad_ausente": les_missing,
            "expediente": expediente[modern],
        })
        grouped = scratch.groupby("categoria", dropna=False).agg(
            registros_persona=("lesividad_ausente", "size"),
            lesividad_ausente=("lesividad_ausente", "sum"),
            accidentes_en_grupo=("expediente", "nunique"),
        ).reset_index()
        grouped["dimension"] = dimension
        grouped["lesividad_disponible"] = grouped["registros_persona"] - grouped["lesividad_ausente"]
        grouped["porcentaje_lesividad_ausente"] = 100 * grouped["lesividad_ausente"] / grouped["registros_persona"]
        subgroup_parts.append(grouped[[
            "dimension", "categoria", "registros_persona", "lesividad_ausente",
            "lesividad_disponible", "porcentaje_lesividad_ausente", "accidentes_en_grupo",
        ]])
    subgroup = pd.concat(subgroup_parts, ignore_index=True)
    subgroup.to_csv(OUT / "ausencia_lesividad_por_grupo.csv", index=False, encoding="utf-8-sig")

    # Period level descriptive metrics; never a test of statistical significance.
    evidence = {
        "filas": len(df),
        "rango_fechas": [dates.min().strftime("%Y-%m-%d"), dates.max().strftime("%Y-%m-%d")],
        "expedientes_con_fechas_inconsistentes_dentro_del_anio": inconsistent_keys,
        "filas_lesividad_modernas": int(modern.sum()),
        "lesividad_modernas_ausentes": int(les_missing.sum()),
        "porcentaje_lesividad_moderna_ausente": float(100 * les_missing.mean()),
        "hash_sha256_fuente": sha256(SOURCE),
        "clave_accidente_2010_2018": "Nº PARTE",
        "clave_expediente_2019_en_adelante": "num_expediente",
        "advertencia_granularidad": "Cada expediente distinto por año se cuenta como un accidente, agrupando todas sus filas persona.",
    }
    (OUT / "metadatos_analisis.json").write_text(pd.Series(evidence).to_json(force_ascii=False, indent=2), encoding="utf-8")

    # Interactive figures with sizes in hover and a clear format boundary.
    fig_annual = go.Figure()
    complete_rows = annual_summary[annual_summary["es_periodo_completo"]]
    fig_annual.add_trace(go.Bar(
        x=complete_rows["year"], y=complete_rows["accidentes"],
        name="Año completo", marker_color=["#507da1" if y < BREAK_YEAR else "#cb6c52" for y in complete_rows["year"]],
        customdata=complete_rows[["registros_persona", "filas_por_accidente"]],
        hovertemplate="Año %{x}<br>Accidentes (expedientes agrupados) %{y:,}<br>Filas persona %{customdata[0]:,}<br>Filas por accidente %{customdata[1]:.2f}<extra></extra>"
    ))
    partial = annual_summary[~annual_summary["es_periodo_completo"]]
    fig_annual.add_trace(go.Bar(
        x=partial["year"], y=partial["accidentes"], name="Periodo parcial (hasta 31-08-2026)",
        marker={"color": "#e7b84b", "pattern": {"shape": "/"}},
        customdata=partial[["registros_persona", "fecha_max"]],
        hovertemplate="Año %{x} parcial<br>Accidentes (expedientes agrupados) %{y:,}<br>Filas persona %{customdata[0]:,}<br>Hasta %{customdata[1]}<extra></extra>"
    ))
    fig_annual.add_vline(x=2018.5, line_dash="dash", line_color="#27384b", annotation_text="Cambio de esquema: 2019")
    fig_annual.update_layout(title="Accidentes por año (filas agrupadas por expediente)", xaxis_title="Año", yaxis_title="Accidentes (expedientes distintos)", barmode="overlay", template="plotly_white")

    fig_ytd = go.Figure()
    fig_ytd.add_trace(go.Bar(
        x=ytd["year"], y=ytd["accidentes_ytd"], name="1 enero–31 agosto",
        marker_color=["#507da1" if y < BREAK_YEAR else ("#cb6c52" if y < 2026 else "#e7b84b") for y in ytd["year"]],
        customdata=ytd["registros_persona_ytd"],
        hovertemplate="Año %{x}<br>Accidentes (expedientes agrupados) %{y:,}<br>Filas persona %{customdata:,}<extra></extra>"
    ))
    fig_ytd.add_vline(x=2018.5, line_dash="dash", line_color="#27384b", annotation_text="Cambio de esquema: 2019")
    fig_ytd.update_layout(title="Comparación con ventana temporal común (1 enero–31 agosto)", xaxis_title="Año", yaxis_title="Accidentes (expedientes distintos)", template="plotly_white")

    fig_missing = go.Figure()
    fig_missing.add_trace(go.Scatter(
        x=missing_annual["year"], y=missing_annual["porcentaje_lesividad_ausente_filas"],
        mode="lines+markers", name="Filas persona",
        customdata=missing_annual[["registros_persona", "lesividad_ausente", "porcentaje_accidentes_con_todas_ausentes"]],
        hovertemplate="Año %{x}<br>Ausencia en personas %{y:.1f}%<br>Filas %{customdata[0]:,}<br>Ausentes %{customdata[1]:,}<br>Accidentes con todas sus lesiones ausentes %{customdata[2]:.1f}%<extra></extra>",
        line_color="#b64e48", marker_size=9,
    ))
    fig_missing.update_layout(title="Ausencia de lesividad por año (esquema detallado, 2019–2026)", xaxis_title="Año", yaxis_title="Registros con lesividad ausente (%)", yaxis_range=[0, max(60, float(missing_annual['porcentaje_lesividad_ausente_filas'].max()) + 5)], template="plotly_white")

    selected = subgroup[(subgroup["registros_persona"] >= 500) & subgroup["dimension"].isin(["tipo_persona", "sexo", "rango_edad", "tipo_vehiculo"])].copy()
    # Retain all role/sex/age groups >=500, and only the ten largest vehicle categories.
    vehicle = selected[selected.dimension.eq("tipo_vehiculo")].nlargest(10, "registros_persona")
    selected = pd.concat([selected[~selected.dimension.eq("tipo_vehiculo")], vehicle]).copy()
    selected["etiqueta"] = selected["dimension"].map({
        "tipo_persona": "Rol", "sexo": "Sexo", "rango_edad": "Edad", "tipo_vehiculo": "Vehículo"
    }) + ": " + selected["categoria"]
    selected = selected.sort_values(["dimension", "porcentaje_lesividad_ausente"])
    fig_groups = go.Figure(go.Bar(
        x=selected["porcentaje_lesividad_ausente"], y=selected["etiqueta"], orientation="h",
        marker_color=selected["porcentaje_lesividad_ausente"], marker_colorscale="Blues",
        customdata=selected[["registros_persona", "lesividad_ausente", "accidentes_en_grupo"]],
        hovertemplate="%{y}<br>Ausente %{x:.1f}%<br>Filas %{customdata[0]:,}<br>Ausentes %{customdata[1]:,}<br>Accidentes representados %{customdata[2]:,}<extra></extra>"
    ))
    fig_groups.update_layout(title="Ausencia de lesividad por subgrupo (2019–2026)", xaxis_title="Registros con lesividad ausente (%)", yaxis_title="Subgrupo", template="plotly_white", height=max(600, 28 * len(selected) + 170), showlegend=False)

    figs = [fig_annual, fig_ytd, fig_missing, fig_groups]
    titles = ["1. Recuento anual", "2. Ventana temporal común", "3. Ausencia por año", "4. Ausencia por subgrupos"]
    html = ["<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>Evolución de accidentes y lesividad</title><style>body{font-family:Arial,sans-serif;max-width:1500px;margin:30px auto;padding:0 20px;color:#23364a}h1{color:#173b57}.note{background:#f1f5f8;padding:14px;border-left:4px solid #507da1}</style></head><body>"]
    html.append("<h1>Evolución temporal y completitud de lesividad</h1>")
    html.append("<p class='note'>Cada accidente se cuenta agrupando todas las filas con el mismo expediente (Nº PARTE hasta 2018; num_expediente desde 2019). El eje temporal marca un cambio de formato y fuente; las diferencias no se atribuyen a cambios reales de siniestralidad. 2026 está incompleto. Las métricas de lesividad usan filas persona.</p>")
    for i, (title, fig) in enumerate(zip(titles, figs)):
        html.append(f"<h2>{title}</h2>")
        html.append(pio.to_html(fig, full_html=False, include_plotlyjs="cdn" if i == 0 else False, config={"responsive": True}))
    html.append("</body></html>")
    (OUT / "evolucion_y_lesividad_plotly.html").write_text("\n".join(html), encoding="utf-8")

    print("ANNUAL_PERIODS")
    print(periods.to_string(index=False))
    print("ANNUAL_COUNTS")
    print(annual_summary.to_string(index=False))
    print("MISSINGNESS")
    print(missing_annual.to_string(index=False))
    print("SUBGROUPS")
    print(subgroup.sort_values(["dimension", "porcentaje_lesividad_ausente"], ascending=[True, False]).to_string(index=False))
    print("EVIDENCE", evidence)


if __name__ == "__main__":
    main()
