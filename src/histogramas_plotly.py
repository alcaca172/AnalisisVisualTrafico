"""Genera histogramas interactivos de campos cuantitativos del CSV combinado."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "accidentes_combinados.csv"
OUT = ROOT / "reports" / "perfilado_inicial"


def to_numeric(series: pd.Series) -> pd.Series:
    values = series.astype("string").str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(values, errors="coerce")


def main() -> None:
    df = pd.read_csv(DATA, sep=";", encoding="utf-8-sig", low_memory=False)
    OUT.mkdir(parents=True, exist_ok=True)

    definitions = [
        ("coordenada_x_utm", "Coordenada X UTM (valor numérico registrado)", "continuous"),
        ("coordenada_y_utm", "Coordenada Y UTM (valor numérico registrado)", "continuous"),
        ("* Nº VICTIMAS", "Recuento de víctimas · variante de columna del archivo", "discrete"),
        ("Nº VICTIMAS * ", "Recuento de víctimas · variante de columna del archivo", "discrete"),
        ("Nº VICTIMAS *", "Recuento de víctimas · variante de columna del archivo", "discrete"),
    ]

    traces = []
    summaries = []
    for index, (column, label, kind) in enumerate(definitions):
        values = to_numeric(df[column])
        numeric = values.dropna()
        q = numeric.quantile([0.25, 0.5, 0.75])
        discrete = kind == "discrete"
        trace = {
            "x": numeric.tolist(),
            "type": "histogram",
            "name": label,
            "opacity": 0.86,
            "marker": {"color": "#356f9f"},
            "nbinsx": 80 if not discrete else None,
            "hovertemplate": "Valor/bin: %{x}<br>Frecuencia: %{y}<extra></extra>",
        }
        if discrete:
            trace["xbins"] = {
                "start": 0.5,
                "end": float(numeric.max()) + 0.5,
                "size": 1,
            }
        traces.append(trace)
        summaries.append(
            {
                "variable": column,
                "etiqueta": label,
                "n_numerico_graficado": int(numeric.size),
                "n_ausente_en_csv": int(df[column].isna().sum()),
                "n_no_convertible": int(df[column].notna().sum() - numeric.size),
                "min": float(numeric.min()),
                "q1": float(q.loc[0.25]),
                "mediana": float(q.loc[0.5]),
                "media": float(numeric.mean()),
                "q3": float(q.loc[0.75]),
                "max": float(numeric.max()),
                "desviacion_std": float(numeric.std()),
                "n_cero": int((numeric == 0).sum()) if "coordenada_" in column else None,
                "tipo_histograma": "continuo (80 bins)" if not discrete else "discreto (ancho de bin = 1)",
            }
        )

    # JSON is embedded locally; only the Plotly.js rendering library is loaded from its pinned CDN.
    trace_json = json.dumps(traces, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    chart_divs = "\n".join(
        f'<section><h2>{i + 1}. {label}</h2><div id="chart{i}" class="chart"></div></section>'
        for i, (_, label, _) in enumerate(definitions)
    )
    plot_calls = []
    for i, (_, label, kind) in enumerate(definitions):
        layout = {
            "title": {"text": label},
            "xaxis": {"title": {"text": "Coordenada UTM (valor registrado)" if kind == "continuous" else "Número de víctimas"}},
            "yaxis": {"title": {"text": "Frecuencia"}},
            "bargap": 0.04,
            "annotations": [{
                "text": f"N numérico = {summaries[i]['n_numerico_graficado']:,} · ausentes/no convertibles omitidos; no imputados",
                "xref": "paper", "yref": "paper", "x": 1, "y": 1.12,
                "showarrow": False, "xanchor": "right", "font": {"size": 12, "color": "#475569"},
            }],
        }
        layout_json = json.dumps(layout, ensure_ascii=False, separators=(",", ":"))
        plot_calls.append(f"Plotly.newPlot('chart{i}', [traces[{i}]], {layout_json}, {{responsive:true,displaylogo:false}});")
    plots_js = "\n".join(plot_calls)
    html = f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Histogramas de variables cuantitativas</title>
<script src="https://cdn.plot.ly/plotly-4.1.1.min.js" charset="utf-8"></script>
<style>body{{font-family:Arial,sans-serif;margin:24px;color:#17212b;max-width:1250px}}h1{{margin-bottom:8px}}.note{{color:#475569;line-height:1.5}}section{{border-top:1px solid #d7dee5;margin-top:24px;padding-top:8px}}.chart{{width:100%;height:390px}}</style>
</head><body><h1>Distribución de variables cuantitativas</h1>
<p class="note">Dataset: accidentes_combinados.csv. Las coordenadas se convirtieron a número para graficarlas; las celdas vacías y las entradas #¡VALOR! se omiten de esos histogramas, mientras que los ceros se conservan. Los tres campos de víctimas se muestran por separado porque proceden de variantes distintas del esquema antiguo. Los códigos e identificadores numéricos se excluyen de histogramas porque representan categorías o claves. La unidad/sistema de coordenadas requiere confirmación documental.</p>
{chart_divs}
<script>const traces={trace_json};
{plots_js}
</script></body></html>'''
    (OUT / "histogramas_plotly.html").write_text(html, encoding="utf-8")
    pd.DataFrame(summaries).to_csv(OUT / "resumen_distribuciones_numericas.csv", index=False, sep=";", encoding="utf-8-sig")

    print(f"Filas del dataset: {len(df):,}")
    print(f"Histogramas generados: {len(traces)}")
    print(f"HTML: {OUT / 'histogramas_plotly.html'}")
    print(pd.DataFrame(summaries)[["variable", "n_numerico_graficado", "n_ausente_en_csv", "n_no_convertible", "min", "mediana", "media", "q3", "max"]].to_string(index=False))


if __name__ == "__main__":
    main()
