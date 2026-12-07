# Datos geoespaciales

## Capas admitidas

| Categoría | Tipo | Geometrías o contenido | Formatos |
|---|---|---|---|
| Perímetro urbano | Vector | Polygon, MultiPolygon | GeoJSON, GeoPackage, Shapefile (ZIP) |
| Inventario de inundaciones | Vector | Puntos o polígonos | Igual |
| Cauces | Vector | Líneas o polígonos | Igual |
| Red vial | Vector | Líneas | Igual |
| Elevación | Ráster | 1–32 bandas | GeoTIFF |
| Imagen satelital | Ráster | 1–32 bandas | GeoTIFF |
| Precipitación | Ráster | 1–32 bandas | GeoTIFF |
| Máscara de agua | Ráster categórico | SCL de Sentinel-2 o binaria (agua = 1) | GeoTIFF |

## Validación

El archivo se **rechaza** (estado *Rechazada*, sin guardar geometrías) cuando:

- no corresponde al formato declarado o está dañado;
- no declara un CRS identificable. Un GeoJSON sin CRS se interpreta como WGS 84 (RFC 7946) solo si sus coordenadas son longitudes y latitudes posibles;
- no tiene entidades, hay entidades sin geometría o el tipo no corresponde a la categoría;
- alguna geometría no es válida (no se corrige automáticamente: se informa la causa);
- supera los límites del alojamiento (tamaño, entidades o valores; ver el README);
- queda fuera de la ventana de estudio (lon −79,85 a −79,45; lat 0,75 a 1,15);
- el perímetro mide menos de 0,5 km² o más de 600 km²;
- un ráster no está georreferenciado o es todo NoData.

Los rásteres se leen restringidos al controlador GeoTIFF y los vectores se comprueban por su contenido, para que un archivo disfrazado (por ejemplo, un VRT) no se abra.

La ventana de estudio es un control de ubicación. **No** delimita el área urbana: eso lo hace el perímetro oficial.

## Cuadrícula común (RF-003)

| Propiedad | Valor |
|---|---|
| CRS | EPSG:32617 (WGS 84 / UTM 17 N; la ciudad está al norte del ecuador) |
| Celda | 12,5 m × 12,5 m |
| Origen | Límites del perímetro redondeados a múltiplos de 12,5 m |
| Máscara | Toda celda que el perímetro toca, incluidas las del borde (cobertura completa) |

Cada versión válida del perímetro genera su cuadrícula y su máscara (GeoTIFF). La **cuadrícula de referencia** se elige así: perímetro real antes que material de prueba; publicado antes que no publicado; y el más reciente. Un ráster alineado a otra cuadrícula aparece como *Cuadrícula anterior* y puede volver a normalizarse.

## Remuestreo y NoData

| Valores | Origen frente a 12,5 m | Método |
|---|---|---|
| Continuos (elevación, reflectancia, lluvia) | Más fino (< 11,25 m) | Promedio de píxeles válidos |
| Continuos | Igual o más grueso | Bilineal |
| Categóricos | Más fino | Moda |
| Categóricos | Igual o más grueso | Vecino más cercano |
| Máscara de validez | Siempre | Vecino más cercano |

**Regla de NoData:** una celda es NoData si el píxel de origen bajo su centro es NoData, si queda fuera del archivo o fuera del perímetro. Los huecos no se rellenan por interpolación.

- Salida continua: `float32`, NoData `-9999`.
- Salida categórica: conserva el tipo y un valor NoData que no coincida con ninguna clase.
- NaN no declarado como NoData se trata como NoData y se avisa.
- Interpolar lluvia o elevación gruesa a 12,5 m **no añade detalle**; la resolución original queda registrada.

La **cobertura** es el porcentaje de celdas del perímetro con dato en todas las bandas.

Los vectores se reproyectan a EPSG:32617 (GeoPackage derivado). Se convertirán en ráster al calcular distancias y densidades (módulo 2).

## Modelo de datos (RF-004)

```
data_sources 1─N layer_versions N─1 layers
layer_versions 1─N layer_assets    (cada objeto de Storage; derived_from → original)
layer_versions 1─N layer_features  (PostGIS, EPSG:4326, índice GiST)
layer_versions 1─N import_jobs
perímetro (layer_version) 1─1 grids 1─N layer_assets
audit_log                          (solo se agregan filas)
```

Cada versión registra fuente, fecha, enlace, condiciones de uso, CRS original y procesado, extensión, cobertura, estado de validación, errores y avisos. Cada archivo registra ruta, tamaño, SHA-256, método y versiones de GDAL, PROJ y GEOS.

Estados de una versión: `awaiting_upload` → `queued` → `processing` → `valid` | `invalid` | `failed`.

- Los originales no se sobrescriben: no hay políticas de actualización ni borrado para el navegador.
- Una versión rechazada se corrige cargando una versión nueva.
- Solo se publica una versión por capa. El material de prueba tiene prohibida la publicación por una restricción de la base.

Los datos reales exigen **condiciones de uso** al importar; solo el material de prueba puede omitirlas.

Un archivo se marca automáticamente como material de prueba si contiene la propiedad `material_prueba` (vector) o la etiqueta `GEOFLOOD_MATERIAL_PRUEBA` (GeoTIFF).

## Almacenamiento

Bucket privado `geodata`:

- `uploads/<usuario>/<versión>/<archivo>`: originales. El navegador solo puede subir la ruta que la API registró para esa persona.
- `processed/<versión>/<trabajo>/<archivo>`: derivados.

La ERS (RNF-BDD-002) pide geometrías en PostGIS y rásteres en almacenamiento de objetos: así queda.

## Variables geoespaciales (RF-005)

Se calculan sobre la cuadrícula de referencia, solo en las celdas del perímetro (el resto es NoData `-9999`).

| Código | Variable | Unidad | Método |
|---|---|---|---|
| `elevacion` | Elevación | m | DEM a la ventana de análisis y a la cuadrícula (bilineal) |
| `pendiente` | Pendiente | grados | Horn, ventana 3 × 3, sobre el terreno sin rellenar |
| `twi` | Índice topográfico de humedad | adimensional | ln(a / máx(tan β, 0,001)) |
| `spi` | Índice de potencia de corriente | m | a · tan β |
| `ndvi` | Vegetación | −1 a 1 | (B08 − B04) / (B08 + B04) |
| `ndbi` | Zonas construidas | −1 a 1 | (B11 − B08) / (B11 + B08) |
| `dist_cauces` | Distancia a cauces | m | Euclidiana exacta del centro de la celda al elemento más cercano; 0 dentro de un polígono de agua |
| `dens_drenaje` | Densidad de drenaje | km/km² | Longitud de líneas en un círculo de radio R, dividida por el área de la ventana |
| `dist_vias` | Distancia a vías | m | Igual que cauces |
| `dens_vial` | Densidad vial | km/km² | Igual que drenaje |

### Análisis hidrológico

- Se calcula desde el DEM **original**, en una ventana de hasta 10 km alrededor de la cuadrícula, a 30 m por defecto (configurable de 12,5 a 90 m) y como máximo 2,5 millones de celdas.
- Depresiones: inundación prioritaria con pendiente mínima (Barnes et al., 2014).
- Flujo: dirección múltiple, reparto proporcional a pendiente^1,1 (Freeman, 1991). `a` es el área acumulada dividida por el ancho de celda.
- El resultado se lleva a la cuadrícula de 12,5 m por interpolación bilineal; no añade detalle.
- Se avisa del porcentaje de celdas cuya cuenca llega al borde del dato: allí TWI y SPI pueden estar subestimados.
- El agua (mar, ríos, estuario) se trata como terreno: sus valores no son interpretables.

### Imagen satelital

La imagen debe identificar sus bandas como `B04`, `B08` y `B11` y contener reflectancia **sin desfase** (en Sentinel-2 L2A reciente, restar 1000 a los valores originales), con las nubes como NoData.

### Contraste con datos reales (área INEC, 27 de noviembre de 2026)

- El 92 % del 2 % de celdas con mayor TWI está a menos de 50 m de un cauce de OpenStreetMap (23 % en celdas al azar).
- NDVI mediano dentro de los polígonos de río: −0,47; fuera: 0,36.
- 10,2 % de las celdas con cuenca que llega al borde del DEM.

### Distancias y densidades

- Radio R: 500 m por defecto (100 a 2000 m). **Pendiente de validar** con quien asesore la hidrología.
- Se usan todos los elementos, también los de fuera del perímetro, para evitar efectos de borde. Si los datos no se extienden lo suficiente, el cálculo lo avisa.
- Los contornos de polígonos de agua no suman longitud a la densidad.
- Discretización: las líneas se reparten en tramos de 1 m entre celdas de 12,5 m y la ventana circular se compone de celdas completas. Con radios pequeños el error relativo por celda es mayor.
- Contraste con datos reales (área INEC, OpenStreetMap, R = 500 m, 200 celdas al azar): las distancias difieren menos de 1 mm del cálculo geométrico; las densidades difieren en mediana 0,001 (drenaje) y 0,016 km/km² (vial), con máximos de 0,05 y 0,15.
- Cada ejecución registra sus entradas (versión y SHA-256), cuadrícula, parámetros, versiones de software, estadísticas y archivos (`runs/<ejecución>/`): GeoTIFF y una imagen PNG para el mapa.

**Antes de modelar:** el área censal del INEC incluye tramos de río y estuario. Habrá que excluir los cuerpos de agua de las celdas de entrenamiento y de los mapas.

## Modelo de susceptibilidad (RF-006 a RF-008)

Entradas: un cálculo de variables sobre la cuadrícula vigente, el inventario de inundaciones y las fuentes de agua. Los valores iniciales se fijaron el 28 de noviembre de 2026, **antes de entrenar ningún modelo**.

| Paso | Criterio inicial |
|---|---|
| Agua excluida | Unión de la capa SCL de Sentinel-2 (clase 6) y los polígonos de la capa de cauces |
| Celdas inundadas | Celdas válidas con algún registro; varios registros en una celda cuentan una vez |
| Celdas no inundadas | A más de 200 m de todo registro, 1 por cada inundada en cada partición; 10 sorteos |
| Bloques | Cuadrados de 1 km; cada bloque pertenece a una sola de 5 particiones, equilibradas por número de registros |
| Franja de separación | No se entrena a 250 m o menos de los bloques que se evalúan |
| VIF | Umbral 5; se retira de una en una la variable con mayor VIF. Se calcula sin usar las etiquetas y, en cada partición, solo con su región de entrenamiento |
| LightGBM | Hiperparámetros fijos (200 árboles de profundidad 3, 7 hojas, mínimo 10 muestras por hoja, tasa 0,03), un hilo y modo determinista |
| Probabilidad final | Promedio de 10 modelos (uno por sorteo) entrenados con todos los registros; escala de 0 a 1 en las celdas válidas, NoData en el resto |

- La franja se eligió por conservación de datos: con 250 m quedan entre 40 y 48 de 75 celdas inundadas para entrenar; con 500 m, entre 24 y 37.
- La probabilidad es **relativa a una muestra 1:1**: ordena zonas, pero no es la frecuencia real de inundación.
- Brier de referencia con 1:1: 0,25. Un modelo útil debe quedar claramente por debajo.
- Cada modelo guarda parámetros, semilla, entradas con SHA-256, conjunto de entrenamiento (CSV), modelos (JSON), métricas por partición y sorteo, VIF y versiones de software. No se usa DVC ni MLflow: `GET /v1/experiments` (JSON o `?format=csv`) junta esos datos en una fila por modelo para compararlos.
- Si no alcanza AUC-ROC ≥ 0,92 y Brier ≤ 0,10 (RNF-CAL-002) queda marcado como **no aceptado**.

### Primer resultado con datos reales (28 de noviembre de 2026)

| Medida | Valor |
|---|---|
| Celdas válidas / agua excluida | 167 589 / 28 080 |
| Registros utilizados | 83 de 123 (75 celdas) |
| AUC-ROC agrupado | **0,652** (0,543 a 0,743 entre sorteos) |
| AUC-ROC por partición (media) | 0,577 a 0,767 |
| Brier agrupado | **0,256** (0,214 a 0,305); referencia 0,25 |
| Meta de la ERS | **No se cumple** |
| Variables excluidas | NDBI (VIF 9,2) |

Repetida en local con las mismas entradas, dio el mismo conjunto de entrenamiento y las mismas métricas. En Render (Linux, modelo `9df1da49-87c9-487d-b152-a187aa9738e0`, 72 s) las métricas agrupadas coinciden con las locales hasta el cuarto decimal. El modelo discrimina poco y su Brier no mejora al de no usar información. Causas posibles, **sin comprobar**: pocos registros; puntos que marcan el lugar reportado y no la extensión; la mayoría atribuidos a lluvias, que pueden depender del alcantarillado (no está entre las variables); falta de precipitación; zonas sin registro que sí se inundan.

## Clases y explicación (RF-009, RF-010, RIE-UI-002)

Cada entrenamiento genera además el mapa de clases y la explicación. Un modelo anterior no los tiene: se entrena uno nuevo.

### Cinco clases (Jenks)

- Rupturas naturales de Fisher-Jenks sobre la probabilidad de las celdas válidas: la partición en cinco intervalos contiguos que minimiza las desviaciones dentro de cada clase.
- Con muchas celdas, los cortes se buscan entre los límites de 2 000 intervalos iguales (error posible: 0,05 % del rango). Con pocos valores el resultado es exacto, y así se comprueba contra una búsqueda exhaustiva en las pruebas.
- Cada clase reúne los valores en (corte anterior, su corte]. Los seis cortes, la superficie por clase y el ajuste (GVF) se guardan con el mapa y en las etiquetas del GeoTIFF (`clases.tif`: 1 a 5, 0 sin dato).
- Los cortes son propios de cada modelo: «alta» en uno no equivale a «alta» en otro.

### SHAP

- Se usa TreeSHAP tal como lo incorpora LightGBM (`pred_contrib`). **No se usa la librería `shap`**, que la ERS sugiere (RNF-RES-001).
- Las contribuciones de un árbol dependen solo del lado que toma la celda en cada nodo. Cada combinación (como mucho 64 con árboles de 7 hojas) se calcula una vez y se copia a las celdas que la comparten: mismo resultado que el cálculo directo, unas seis veces más rápido.
- Cada ejecución comprueba en 500 celdas que coincide con el cálculo directo y que base + contribuciones reproduce la puntuación del modelo; si difiere en más de 0,000001, falla.
- Unidad: log-odds (puntuación interna). Con 10 modelos se promedian las contribuciones; la probabilidad del mapa promedia probabilidades, cercana pero no idéntica.
- Se guarda: importancia global (media del valor absoluto), efecto medio por grupos de valores de cada variable y, en `explicacion.tif`, la contribución y el valor de cada variable por celda.
- Consulta por punto: `POST /v1/models/{id}/explain` (permiso `layers.read`). La API descarga el archivo una vez, comprueba su SHA-256 y lee la celda.

### Resultado con datos reales (ejecución local, 28 de noviembre de 2026)

| Clase | Probabilidad relativa | km² | Del área |
|---|---|---:|---:|
| Muy baja | 0,022 a 0,202 | 7,24 | 27,6 % |
| Baja | 0,202 a 0,372 | 5,11 | 19,5 % |
| Media | 0,372 a 0,542 | 4,99 | 19,1 % |
| Alta | 0,542 a 0,715 | 4,95 | 18,9 % |
| Muy alta | 0,715 a 0,944 | 3,90 | 14,9 % |

GVF 0,962. Importancia: distancia a vías 23,4 %, elevación 21,6 %, densidad vial 13,2 %, SPI 11,5 %, distancia a cauces 10,5 %, NDVI 5,8 %, densidad de drenaje 5,2 %, pendiente 5,0 %, TWI 3,9 %.

En las 167 589 celdas, el cálculo agrupado difiere del directo en menos de 1e-14. El proceso completo tardó 20 s en un equipo local y 111 s en Render (modelo `e9c308a7-113f-460c-8ab1-3e646ae27fe3`), con los mismos cortes e importancias. En producción, 15 puntos consultados dieron la misma clase que el mapa; la primera consulta tardó 3,7 s y las siguientes unos 0,5 s.

**Advertencia de interpretación:** las dos variables viales suman el 36,6 % y estar junto a una vía sube la puntuación. Es compatible con un **sesgo de reporte** (se registran más eventos donde hay gente y acceso) más que con una causa física; no se ha comprobado. El modelo, además, no está aceptado.

### Análisis adicional: sin variables de vías

Declarado como análisis complementario; **no sustituye al resultado principal**. Mismas entradas, parámetros y semilla, retirando la capa de red vial del cálculo (modelo 3, `9a5f5067-8482-4ee1-bb83-5b7a2627ea03`).

| | Principal (modelo 2) | Sin vías (modelo 3) |
|---|---:|---:|
| Variables en el modelo | 9 | 7 |
| AUC-ROC medio (rango) | 0,652 (0,543 a 0,743) | 0,587 (0,527 a 0,665) |
| Brier medio | 0,256 | 0,282 |
| AUC por partición | 0,77 · 0,58 · 0,61 · 0,71 · 0,62 | 0,67 · 0,65 · 0,58 · 0,59 · 0,55 |
| Mayor peso SHAP | distancia a vías 23 %, elevación 22 %, densidad vial 13 % | elevación 27 %, NDVI 21 %, distancia a cauces 16 % |

Sin las variables viales el modelo discrimina menos y queda cerca del azar. Parte de la capacidad del modelo principal viene de la cercanía a las vías, lo que es compatible con un sesgo de reporte. No es una prueba: los rangos se solapan y no se hizo un contraste estadístico.

## Publicación y exportación (RF-011, RF-012)

- Se publica un modelo solo si cumple la meta, es de datos reales, tiene sus clases y todas sus fuentes registran condiciones de uso. Lo impide la base.
- El visor público muestra las cinco clases con filtro por clase, fecha, métricas y fuentes. Solo la imagen del mapa publicado es legible sin cuenta.
- Exportación para el equipo: GeoTIFF (probabilidad y clases), GeoJSON (un polígono por zona continua de la misma clase, con su área) y un reporte imprimible con fecha, área y versión del modelo.
- WMS y WFS: ver [operación](operacion.md).

## Versiones nativas

| Componente | En el contenedor |
|---|---|
| Python | 3.12.16 (imagen fijada por digest) |
| Rasterio / GDAL / PROJ | 1.5.2 / 3.12.2 / 9.8.1 |
| pyogrio / GDAL | 0.13.0 / 3.12.4 |
| pyproj / PROJ | 3.8.0 / 9.8.1 |
| Shapely / GEOS | 2.2.0 / 3.14.1 |

Se obtienen de los wheels de Linux fijados con hash en `requirements.txt`; el build falla si cambian (`python -m app.versions --check`). En Windows los mismos paquetes traen PROJ 9.7.1.
