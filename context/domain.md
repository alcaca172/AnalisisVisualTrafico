# Contexto del dominio
## Entorno y terminología
El proyecto estudia accidentes de tráfico en la ciudad de Madrid. En la decisión del estudiante del 2026-11-19, el público principal del dashboard pasa a ser el personal técnico municipal, para explorar concentración y características de los accidentes que orienten dónde investigar mejoras de infraestructura. La ciudadanía queda como público potencial secundario, con una tarea aún por definir. Los datos se organizan en dos entidades: **Accidente**, con atributos del suceso, tiempo, localización, meteorología y tipo; y **Persona**, con atributos del vehículo, rol en el accidente, edad, sexo, lesiones y resultados de alcohol/drogas. Un accidente puede tener varias personas involucradas (relación uno a muchos).

El documento describe los datos principales como correspondientes a 2010-2026, aunque el título del PDF dice 2009-2026. También señala un cambio de estructura: los datos hasta 2018 tienen una estructura distinta a los de 2019 en adelante. Ambas cuestiones requieren verificación en los archivos reales.

## Conceptos importantes
| Término | Definición operacional | Fuente |
|---|---|---|
| Accidente | Suceso de tráfico identificado por número de expediente, con fecha/hora, localización y características del accidente. | PDF del proyecto; confirmar esquema y granularidad en datos originales. |
| Persona involucrada | Registro de una persona asociada a un accidente, con tipo de vehículo/persona y atributos demográficos y de lesividad. | PDF del proyecto; confirmar si cada fila representa una persona-accidente. |
| Lesividad / gravedad | Clasificación descriptiva de las lesiones. Para el modelo propuesto, se plantea derivar una etiqueta de ingreso hospitalario grave desde `lesividad`; el criterio exacto de qué categorías se consideran graves no está definido. | PDF del proyecto. |
| Panel informativo | Panel urbano cuyo mensaje se quiere contrastar espacialmente con la ubicación de accidentes. Proximidad no implica que el mensaje causara o evitara un accidente. | PDF del proyecto; fuente de mensajes y ubicaciones aún por documentar. |
| Intensidad Media Diaria (IMD) | Medida complementaria propuesta de volumen diario de tráfico para contextualizar recuentos de accidentes. Definición, cobertura y unidad aún pendientes de obtener. | PDF del proyecto; dataset aún por buscar. |

## Supuestos y restricciones del dominio
- La relación accidente-persona es uno a muchos según la descripción del equipo; validar claves y cardinalidad antes de unir o agregar.
- El número de expediente se describe como identificador alfanumérico único del accidente. Validar unicidad dentro de cada año y entre ficheros.
- Las coordenadas se describen como UTM en texto; zona, datum y unidades deben verificarse antes de convertirlas a latitud/longitud.
- La positividad de drogas aparece como `1` o nulo según el documento. No sustituir nulos por cero hasta confirmar que nulo significa negativo y no desconocido/no registrado.
- El PDF propone comparar 2010-2018 con 2019 en adelante porque cambia la estructura del dataset. Armonizar campos y evaluar comparabilidad antes de interpretar diferencias.
- Los datos describen personas involucradas en accidentes. Sin datos de exposición (por ejemplo, IMD u otra medida adecuada), no permiten estimar directamente el riesgo individual o poblacional de sufrir un accidente.
- La presencia o proximidad de un panel, por sí sola, no permite estimar su utilidad preventiva ni atribuir efectos causales.

## Interpretaciones que deben evitarse
- No llamar «perfil problemático» a grupos demográficos; describir patrones con neutralidad, denominadores adecuados y límites de cobertura.
- No interpretar recuentos como tasas sin denominador de exposición.
- No atribuir a lluvia, estado del pavimento, paneles u otros factores un efecto causal a partir de asociaciones observacionales.
- No asumir que los nulos en alcohol/drogas equivalen a resultados negativos.
- No comparar periodos como si la definición, cobertura y estructura fueran homogéneas sin validarlo.
- No definir gravedad clínica hasta acordar qué categorías de `lesividad` componen la etiqueta objetivo.
