# Límite urbano de Esmeraldas: reconstrucción desde el PUGS 2024

Fecha: 2 de diciembre de 2026. **Estado: importado en producción como perímetro de referencia, a pedido del responsable del proyecto. Es una reconstrucción propia, pendiente de que el GAD confirme el sistema de referencia. Las variables y un modelo nuevo ya se calcularon sobre él; el modelo no cumple la meta.**

Fuente: PDF de la reforma de la ordenanza del PDOT y PUGS 2024 del cantón Esmeraldas, fechado el 2 de noviembre de 2024 en el nombre del archivo (744 páginas, SHA-256 `8e55edad132d715ff27c23cb2380df5ec64249bdb3c9ad2ffdd9fd1fc4b4e617`). Las páginas se citan por su posición en el PDF; en la sección del PUGS, la numeración impresa es la del PDF menos 460.

## Resultado

- **1.794 vértices** extraídos del Cuadro 15, sin números faltantes ni repetidos.
- **36 contornos** cerrados y válidos, que usan todos los vértices.
- El contorno 36 (puntos 966 a 1794) es el **límite de la cabecera cantonal**: **3.879,98 ha** (38,80 km²).
- El PDF **no declara el sistema de referencia**. Se dedujo **WGS 84 / UTM 17 S (EPSG:32717)** por su encaje con las vías.

## Páginas revisadas

| PDF | Contenido |
|---|---|
| 24 a 32 | Articulado: segunda copia de la tabla de coordenadas |
| 522 | Reajuste del límite (anota «3.880,99 hectáreas») e Ilustración 48, que rotula la Isla Luis Vargas Torres |
| 523 y 524 | Subclasificación del suelo (Ilustración 49) y asentamientos en suelo rural (Ilustración 50) |
| 526 | Incorporaciones al límite, Ilustración 52 y remisión al «mapa Anexo 1» |
| 527 a 534 | Cuadro 15: coordenadas (225 filas por página; 219 en la última) |
| 535 y 536 | Título del Cuadro 15, Cuadro 16 e Ilustración 53 (superficies) |

El número «Cuadro 15» se usa dos veces: en la página 521 (tamaño de la ciudad) y en la 535 (coordenadas).

## Comprobaciones de la extracción

| Comprobación | Resultado |
|---|---|
| Lectura por celdas (`pdfplumber`) frente a otro lector (`pdftotext -raw`) | 1.794 de 1.794 iguales |
| Cuadro 15 frente a la tabla del articulado | Iguales: 1.781 por texto y los 13 restantes revisados en la imagen de la página |
| Filas con este y norte sin decimales | 41; se conservan como están |
| Coordenadas repetidas | 36 cierres de contorno; además, puntos consecutivos iguales (887-888, 1517-1518, 1762-1763) y un vértice común entre los contornos 29 y 30 (890 y 897) |

## Contornos

Un contorno empieza en un vértice y termina donde su coordenada se repite. No hay superposiciones ni contornos dentro de otros.

| Contorno | Puntos | ha | Contorno | Puntos | ha |
|--:|---|--:|--:|---|--:|
| 1 | 1-69 | 19,93 | 19 | 550-573 | 11,76 |
| 2 | 70-114 | 44,19 | 20 | 574-593 | 8,02 |
| 3 | 115-127 | 5,75 | 21 | 594-627 | 12,12 |
| 4 | 128-134 | 3,09 | 22 | 628-632 | 2,00 |
| 5 | 135-195 | 131,87 | 23 | 633-641 | 4,87 |
| 6 | 196-246 | 16,07 | 24 | 642-652 | 8,66 |
| 7 | 247-294 | 20,36 | 25 | 653-662 | 11,38 |
| 8 | 295-310 | 5,48 | 26 | 663-683 | 25,77 |
| 9 | 311-348 | 119,75 | 27 | 684-870 | 387,57 |
| 10 | 349-368 | 97,83 | 28 | 871-881 | 7,38 |
| 11 | 369-375 | 6,08 | 29 | 882-892 | 4,66 |
| 12 | 376-391 | 7,89 | 30 | 893-898 | 8,98 |
| 13 | 392-444 | 30,93 | 31 | 899-903 | 7,29 |
| 14 | 445-503 | 79,36 | 32 | 904-919 | 7,88 |
| 15 | 504-519 | 10,64 | 33 | 920-925 | 2,11 |
| 16 | 520-529 | 2,48 | 34 | 926-947 | 4,45 |
| 17 | 530-536 | 3,54 | 35 | 948-965 | 18,87 |
| 18 | 537-549 | 4,66 | **36** | **966-1794** | **3.879,98** |

La forma del contorno 36 coincide a la vista con las ilustraciones 48, 49 y 52: refinería al oeste, puerto al norte, área protegida excluida e Isla Luis Vargas Torres incluida. No se hizo una superposición georreferenciada de esas imágenes. Los otros 35 contornos son compatibles con las cabeceras parroquiales y asentamientos en suelo rural de la Ilustración 50; no se les asignó nombre.

## Sistema de referencia

No se encontró declaración de datum ni el mapa del Anexo 1 en el texto extraído del PDF (las imágenes de las 744 páginas no se revisaron una por una). Las coordenadas son UTM zona 17 con falso norte de 10.000.000 m. Se comparó la posición de 1.382 vértices con la red vial de OpenStreetMap:

| Hipótesis | Vértices a menos de 15 m de una vía |
|---|--:|
| WGS 84 / UTM 17 S | 40,4 % |
| PSAD56 / UTM 17 S (unos 440 m de diferencia) | 18,4 % |

Al desplazar los vértices en pasos de 25 m hasta ±600 m, el máximo queda exactamente sin desplazamiento. Es una evidencia fuerte, pero externa al documento. La prueba no distingue entre WGS 84 y SIRGAS, que difieren muy poco.

## Dudas para confirmar con el GAD

1. Sistema de referencia oficial de las coordenadas.
2. Superficies que no concuerdan:

| Cifra del PDF | Página | Frente a la reconstrucción |
|---|--:|---|
| 3.880,99 ha, reajuste del límite urbano 2024 | 522 | Contorno 36: 3.879,98 ha (1,01 ha menos) |
| 2.438,05 ha, «tamaño de la ciudad, límite urbano» | 521 | No coincide; en el cuadro es la suma de áreas de vivienda, equipamientos, vías y verdes |
| 4.101,87 ha, suelo urbano del cantón | 536 | Los 36 contornos suman 5.023,63 ha (921,76 ha más) |

3. Qué contornos forman la «ciudad de Esmeraldas» y el nombre de los demás.
4. Mapa del Anexo 1 y capa en Shapefile o GeoPackage.
5. Condiciones de uso y publicación.

Texto sugerido:

> Asunto: Confirmación del límite urbano del PUGS 2024
>
> Solicito, en formato Shapefile o GeoPackage, el límite urbano aprobado en la reforma del PUGS 2024 y el mapa del Anexo 1. Pido confirmar el sistema de referencia de las coordenadas del Cuadro 15, la correspondencia entre las superficies de 3.880,99 ha, 2.438,05 ha y 4.101,87 ha, el nombre de cada polígono, la fecha de vigencia y las condiciones de uso y publicación.

## Comparación con el perímetro actual (área censal del INEC)

| | Perímetro actual | Cabecera reconstruida |
|---|--:|--:|
| Superficie | 30,14 km² | 38,80 km² |
| Celdas de 12,5 m | 195.824 | 251.323 |
| Registros del inventario dentro (de 123) | 83 | 92 |

Comparten 23,14 km²; 15,66 km² están solo en la reconstrucción y 7,00 km² solo en el área censal.

## Archivos

En `datos/limite_urbano/` (fuera de Git):

| Archivo | Contenido |
|---|---|
| `vertices_limite_urbano.csv` | `punto`, `este`, `norte`, `pagina_pdf` |
| `limite_urbano_reconstruccion_epsg32717.gpkg` | Capas `contornos` (36) y `cabecera_cantonal`, en el sistema de origen |
| `limite_cabecera_reconstruccion_wgs84.geojson` | **Contorno 36, para importar como perímetro** |
| `suelo_urbano_contornos_reconstruccion_wgs84.geojson` | Los 36 contornos, para consulta en un SIG |
| `superposicion_cabecera.png`, `superposicion_36_contornos.png` | Contornos sobre vías, cauces y área censal |

Scripts: [extraer_limite_urbano.py](../scripts/datos/extraer_limite_urbano.py) y [construir_limite_urbano.py](../scripts/datos/construir_limite_urbano.py).

## Prueba del importador

Con el validador vectorial del backend ejecutado en local:

| Archivo | Resultado |
|---|---|
| `limite_cabecera_reconstruccion_wgs84.geojson` | Aceptado: 38,80 km², 1 parte; aviso `crs_assumed` (GeoJSON sin CRS declarado, se lee como WGS 84) |
| GeoJSON de los 36 contornos | Rechazado como perímetro: los contornos del sur quedan fuera de la ventana de estudio (latitud mínima 0,75) |
| GeoPackage | Rechazado: el importador exige una sola capa |

En el equipo de desarrollo no se pudo calcular la cuadrícula porque Windows bloquea `rasterio`; se calculó en el servidor al importar.

## Importación en producción (2 de diciembre de 2026)

| Dato | Valor |
|---|---|
| Capa | `Límite urbano PUGS 2024 (cabecera cantonal)`, versión 1 (`15d62889-159d-4815-978a-873bb007b3bd`) |
| Resultado | Válida: 38,80 km², 1 parte; aviso `crs_assumed`. Sin publicar |
| Cuadrícula de referencia | `7bc566c3-2cd4-406e-ac99-f03d8efed968`: 789 × 986, 251.323 celdas de 12,5 m |
| Cuenta usada | Temporal, eliminada al terminar |

La capa del área censal del INEC se conserva.

## Recálculo sobre el límite nuevo (2 de diciembre de 2026)

Se normalizaron los rásteres (cobertura: elevación 100 %, Sentinel-2 99,77 %, agua 99,92 %), se calcularon las variables (`6574a8b0-621d-44a1-a3e1-1fe39ddd055f`; radio 500 m, hidrología 30 m) y se entrenó un modelo (`00919635-aa15-4028-bd47-904b67a6a60c`) con los mismos parámetros que el anterior. Una sola ejecución; no se publicó nada.

| | Área censal INEC | Límite PUGS 2024 |
|---|--:|--:|
| AUC-ROC (media de 10 sorteos) | 0,652 | 0,772 (0,719 a 0,823) |
| Brier | 0,256 | 0,200 |
| Celdas positivas | 75 | 77 |
| Cumple la meta (≥ 0,92 y ≤ 0,10) | No | No |

### La subida no demuestra un modelo mejor

Cambió el área, así que cambiaron las celdas «no inundadas» y las dos cifras no son comparables. En el modelo nuevo, el 47,7 % de esas celdas está fuera del área censal anterior, en zonas más altas, empinadas y con vegetación, fáciles de distinguir de los sitios con reportes.

AUC-ROC de una sola variable sobre la muestra de cada modelo:

| Variable (invertida) | Anterior | Nuevo, todas las celdas | Nuevo, «no inundadas» solo dentro del área anterior |
|---|--:|--:|--:|
| NDVI | 0,646 | 0,701 | 0,575 |
| Pendiente | 0,590 | 0,661 | 0,537 |
| Elevación | 0,627 | 0,747 | 0,628 |

Al quitar las celdas añadidas, la ventaja desaparece en estas variables. Es una comprobación descriptiva posterior, no una nueva evaluación del modelo completo. Una buena parte de la mejora corresponde probablemente a separar ciudad de laderas sin reportes, no inundable de no inundable.

### Pendiente

- Cauces: la advertencia de distancia más allá del borde de los datos subió de 6,5 % a 12,2 % de las celdas. Se volvieron a descargar con el límite nuevo (2 de diciembre, rectángulo 0,86819 S, −79,74304 O, 1,01543 N, −79,61850 E) y el archivo resultante es **idéntico** al anterior (82 entidades): OpenStreetMap no tiene cauces registrados al oeste de −79,7074. No se importó ni se recalculó. Para completarlos hace falta otra fuente (cartografía hidrográfica del GAD o del IGM).
- 31 de los 123 registros quedan fuera de las celdas válidas.

## Cómo cargar una versión nueva desde el panel técnico

Si el GAD entrega la capa oficial o corrige el sistema de referencia. **Importar otro perímetro cambia la referencia del proyecto:** obliga a normalizar los rásteres, recalcular las variables y volver a entrenar ([operación](operacion.md)).

1. En el panel técnico, **Importar capa**.
2. Tipo: **Perímetro urbano**. Archivo en GeoJSON, GeoPackage de una sola capa o Shapefile en ZIP.
3. Nombre: `Límite urbano PUGS 2024 (cabecera cantonal)`, para que quede como versión nueva.
4. Completar fuente, institución, fecha y condiciones de uso.
5. **Subir y validar**, y revisar el trazo en el mapa.

La aplicación está en Vercel, Supabase y **Render** (no Cloud Run) y se usa desde el navegador.
