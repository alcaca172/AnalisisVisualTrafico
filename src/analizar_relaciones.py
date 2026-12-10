"""Cruces descriptivos de variables del esquema detallado por lesividad."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "accidentes_combinados.csv"
OUT = ROOT / "reports" / "relaciones_variables"


def main() -> None:
    df_all = pd.read_csv(DATA, sep=";", encoding="utf-8-sig", low_memory=False)
    # The detailed schema has lowercase fields. Keep the older schema separate.
    df = df_all[df_all["fecha"].notna()].copy()
    OUT.mkdir(parents=True, exist_ok=True)

    definitions = [
        ("tipo_vehiculo", "Tipo de vehículo", "top", 12),
        ("tipo_persona", "Papel de la persona", "all", None),
        ("rango_edad", "Tramo de edad", "age", None),
        ("sexo", "Sexo registrado", "all", None),
        ("positiva_alcohol", "Resultado de alcohol", "fixed", ["S", "N"]),
        ("estado_meteorológico", "Estado meteorológico", "min_n", 500),
    ]
    severity_order = df["lesividad"].value_counts(dropna=True).index.tolist()
    age_order = [
        "Menor de 5 años", "De 6 a 9 años", "De 10 a 14 años", "De 15 a 17 años",
        "De 18 a 20 años", "De 21 a 24 años", "De 25 a 29 años", "De 30 a 34 años",
        "De 35 a 39 años", "De 40 a 44 años", "De 45 a 49 años", "De 50 a 54 años",
        "De 55 a 59 años", "De 60 a 64 años", "De 65 a 69 años", "De 70 a 74 años",
        "Más de 74 años", "Desconocido",
    ]
    plots = []
    long_rows = []
    factor_summaries = []

    for variable, label, selection, arg in definitions:
        pair = df[[variable, "lesividad"]].dropna()
        base_n = len(pair)
        if selection == "top":
            categories = pair[variable].value_counts().head(arg).index.tolist()
            omitted_n = int((~pair[variable].isin(categories)).sum())
        elif selection == "age":
            categories = [category for category in age_order if category in set(pair[variable])]
            omitted_n = int((~pair[variable].isin(categories)).sum())
        elif selection == "fixed":
            categories = [category for category in arg if category in set(pair[variable])]
            omitted_n = int((~pair[variable].isin(categories)).sum())
        elif selection == "min_n":
            counts = pair[variable].value_counts()
            categories = counts[counts >= arg].index.tolist()
            omitted_n = int((~pair[variable].isin(categories)).sum())
        else:
            categories = pair[variable].value_counts().index.tolist()
            omitted_n = 0

        shown = pair[pair[variable].isin(categories)]
        counts = pd.crosstab(shown[variable], shown["lesividad"]).reindex(
            index=categories, columns=severity_order, fill_value=0
        )
        row_totals = counts.sum(axis=1)
        percentages = counts.div(row_totals, axis=0).mul(100)

        customdata = []
        for category in categories:
            row = []
            n_group = int(row_totals.loc[category])
            for severity in severity_order:
                n_cell = int(counts.loc[category, severity])
                row.append([n_cell, n_group])
                long_rows.append(
                    {
                        "variable_grupo": variable,
                        "categoria_grupo": category,
                        "n_grupo": n_group,
                        "lesividad": severity,
                        "n_filas": n_cell,
                        "pct_dentro_grupo": round(float(percentages.loc[category, severity]), 4),
                    }
                )
            customdata.append(row)

        plot = {
            "type": "heatmap",
            "x": severity_order,
            "y": categories,
            "z": [[float(value) for value in row] for row in percentages.values.tolist()],
            "customdata": customdata,
            "colorscale": "Blues",
            "zmin": 0,
            "zmax": 100,
            "colorbar": {"title": "% del grupo"},
            "hovertemplate": "Grupo: %{y}<br>Lesividad: %{x}<br>% dentro del grupo: %{z:.1f}%<br>Filas: %{customdata[0]} de %{customdata[1]}<extra></extra>",
        }
        n_shown = int(len(shown))
        plot_title = f"{label} × lesividad · porcentajes dentro de cada grupo · N={n_shown:,}"
        plots.append((plot_title, plot, max(520, 210 + 32 * len(categories))))

        factor_summaries.append(
            {
                "variable": variable,
                "etiqueta": label,
                "filas_esquema_detallado": int(len(df)),
                "filas_completas_variable_lesividad": int(base_n),
                "filas_graficadas": n_shown,
                "filas_omitidas_por_top_o_umbral": omitted_n,
                "nulos_variable_en_esquema": int(df[variable].isna().sum()),
                "nulos_lesividad_en_esquema": int(df["lesividad"].isna().sum()),
                "categorias_mostradas": " | ".join(map(str, categories)),
            }
        )

    plot_calls = []
    sections = []
    for i, (title, plot, height) in enumerate(plots):
        sections.append(f'<section><h2>{title}</h2><div id="heat{i}" style="height:{height}px"></div></section>')
        layout = {
            "title": {"text": title},
            "xaxis": {"title": {"text": "Categoría de lesividad"}, "automargin": True, "tickangle": -25},
            "yaxis": {"title": {"text": "Categoría del grupo"}, "automargin": True, "autorange": "reversed"},
            "margin": {"l": 190, "r": 90, "t": 80, "b": 145},
            "font": {"size": 11},
        }
        plot_json = json.dumps(plot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        layout_json = json.dumps(layout, ensure_ascii=False, separators=(",", ":"))
        # Plotly.newPlot expects an array of trace objects as its second argument.
        plot_calls.append(f"Plotly.newPlot('heat{i}', [{plot_json}], {layout_json}, {{responsive:true,displaylogo:false}});")

    html = f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relaciones entre variables y lesividad</title>
<script src="https://cdn.plot.ly/plotly-4.1.1.min.js" charset="utf-8"></script>
<style>body{{font-family:Arial,sans-serif;margin:24px;color:#17212b;max-width:1450px}}h1{{margin-bottom:8px}}.note{{color:#475569;line-height:1.55}}section{{border-top:1px solid #d7dee5;margin-top:26px;padding-top:10px}}</style>
</head><body><h1>Relaciones descriptivas con lesividad</h1>
<p class="note">Se analiza solo el esquema detallado (fecha no ausente), en filas de persona involucrada. Cada celda muestra la composición porcentual de lesividad dentro de la categoría del grupo; el recuento y denominador aparecen al pasar el cursor. Los porcentajes son descriptivos, no tasas de riesgo ni efectos ajustados. Se excluyen las filas sin lesividad. Para vehículos se muestran las 12 categorías con más filas completas; para meteorología se excluyen categorías con menos de 500 filas completas. No se analiza positiva_droga porque solo tiene valor observado 1 y el resto está ausente.</p>
{''.join(sections)}
<script>{''.join(plot_calls)}</script></body></html>'''
    (OUT / "relaciones_lesividad_plotly.html").write_text(html, encoding="utf-8")
    pd.DataFrame(long_rows).to_csv(OUT / "tablas_cruzadas_lesividad.csv", index=False, sep=";", encoding="utf-8-sig")
    pd.DataFrame(factor_summaries).to_csv(OUT / "resumen_relaciones.csv", index=False, sep=";", encoding="utf-8-sig")

    print(f"SHA-256: {hashlib.sha256(DATA.read_bytes()).hexdigest()}")
    print(f"Filas del esquema detallado: {len(df):,}; lesividad ausente: {int(df['lesividad'].isna().sum()):,} ({100 * df['lesividad'].isna().mean():.3f}%)")
    print(pd.DataFrame(factor_summaries)[["variable", "filas_completas_variable_lesividad", "filas_graficadas", "filas_omitidas_por_top_o_umbral", "nulos_variable_en_esquema"]].to_string(index=False))
    print("\nPorcentajes descriptivos de filas con ingreso superior a 24 horas / fallecido:")
    details = pd.DataFrame(long_rows)
    for severity in ["Ingreso superior a 24 horas", "Fallecido 24 horas"]:
        selected = details[(details["lesividad"] == severity) & (details["n_grupo"] >= 500)]
        print(f"\n{severity}")
        print(selected.sort_values("pct_dentro_grupo", ascending=False).groupby("variable_grupo", sort=False).head(3)[["variable_grupo", "categoria_grupo", "n_grupo", "n_filas", "pct_dentro_grupo"]].to_string(index=False))
    print(f"\nHTML: {OUT / 'relaciones_lesividad_plotly.html'}")


if __name__ == "__main__":
    main()
