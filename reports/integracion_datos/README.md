# Integración de paneles y calendario

## Paneles

Se integraron las 83 ubicaciones de `data/paneles_ubicacion.csv` con los dispositivos, topologías, fases, símbolos y textos de `data/paneles_informacion_detalles.xml`, usando `nombre` ↔ `VMS_ID` como clave. La clave coincide para 73 ubicaciones; quedan 10 ubicaciones sin ficha XML y ningún dispositivo XML sin ubicación. El resultado tiene 120 filas: una por cada fase de mensaje (110 fases) y una fila sin fase para cada una de las 10 ubicaciones sin detalle.

Las 320 líneas XML con texto se conservan en `texto_fase`; las siete líneas XML sin texto se conservan como posición/alineación en `lineas_sin_texto`. Los símbolos y topologías de cada fase/panel se conservan en sus columnas homónimas. No se asigna fecha de vigencia a un mensaje: el XML no la contiene.

## Calendario

Se generó `data/accidentes_combinados_calendario.csv`, una copia extendida del combinado de 608.637 filas, con `es_festivo` y `tipo_dia_calendario`. La unión usa fecha de accidente normalizada y `Dia` del calendario.

- 527.647 registros con día clasificado: 14.176 marcados `True` (categoría `festivo`) y 513.471 `False` (categorías `laborable`, `sabado` o `domingo`).
- 80.990 quedan nulos: 80.902 entre 2010 y 2012, fuera del calendario, y 88 correspondientes al 29-02-2016, fecha que falta en el archivo aunque cae dentro de su rango declarado.
- No se imputaron fechas no cubiertas ni se consideró que sábado/domingo fueran festivo.
- El combinado fuente no se sobrescribió.

## Archivos y reproducción

- Derivados: `data/paneles_informacion_combinados.csv` y `data/accidentes_combinados_calendario.csv`.
- Código: `src/integrar_paneles_calendario.py`.
- Conteos de unión, cobertura y SHA-256 de las fuentes: `resumen_integracion.json`.
- Las ubicaciones sin mensaje temporal y la cobertura parcial del calendario limitan los análisis de accidentes por panel y día festivo.
