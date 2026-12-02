# Fuentes de datos

Recopilación del 27 de noviembre de 2026. Los archivos están en `datos/`, que **no se versiona**: haz una copia de respaldo. Se pueden regenerar con los scripts de `scripts/datos/`.

## Archivos listos para importar

Importa **primero el perímetro**, para que las demás capas se comprueben contra él. Ninguno es material de prueba.

| Orden | Archivo en `datos/` | Tipo de capa | Contenido |
|:-:|---|---|---|
| 1 | `perimetro/area_urbana_censal_INEC_2022_esmeraldas_2026-11-27.geojson` | Perímetro urbano | 30,14 km², 2 partes |
| 2 | `openstreetmap/cauces_osm_2026-11-27.geojson` | Cauces | 82 entidades (líneas y polígonos) |
| 3 | `openstreetmap/red_vial_osm_2026-11-27.geojson` | Red vial | 4 025 líneas |
| 4 | `inventario_inundaciones/inundaciones_sgr_2010_2023_zona_2026-11-27.geojson` | Inventario de inundaciones | 123 puntos |

Los cuatro pasaron localmente la misma validación que aplica el servidor.

### Valores para el formulario

| Capa | Nombre sugerido | Fuente | Fecha | Condiciones de uso |
|---|---|---|---|---|
| Perímetro | `Área urbana censal INEC 2022` | `INEC, capa de sectores censales (Censo 2022)` | 2024-02-16 | `Delimitación derivada; no es el límite municipal. Citar al INEC. Revisar sus condiciones antes de publicar.` |
| Cauces | `Cauces OpenStreetMap` | `OpenStreetMap` | 2026-11-27 | `ODbL 1.0. © colaboradores de OpenStreetMap.` |
| Red vial | `Red vial OpenStreetMap` | `OpenStreetMap` | 2026-11-27 | `ODbL 1.0. © colaboradores de OpenStreetMap.` |
| Inventario | `Inundaciones registradas SGR` | `Secretaría de Gestión de Riesgos` | 2023-07-14 | `Información pública; citar SGR (2023). Sin garantía de integridad ni exactitud.` |

La fecha del perímetro es la de publicación del archivo del INEC; la del inventario, la de su registro más reciente en la zona.

## 1. Perímetro

**Límite municipal oficial: no se obtuvo.** La ordenanza que aprueba el PDOT y el PUGS 2021 del cantón Esmeraldas indica en su artículo 24 que el anexo *b)* contiene los «mapas con la definición de los límites urbanos actuales», pero ese anexo no está en el PDF publicado.

La reforma PUGS 2024 sí incluye una tabla de coordenadas. Con ella se hizo una [reconstrucción del límite urbano](limite-urbano.md) (2 de diciembre de 2026), pendiente de que el GAD confirme el sistema de referencia. Se importó en producción y es el perímetro de referencia, con variables y un modelo nuevos calculados sobre él.

**Alternativa obtenida: área urbana censal del INEC.**

- Origen: [CapaSectores.zip](https://www.ecuadorencifras.gob.ec/documentos/web-inec/capa/CapaSectores.zip), sectores censales anonimizados con indicadores del Censo 2022 (CRS original EPSG:32717).
- Método: unión de 430 sectores de la parroquia 080150 (cabecera cantonal), excluidos los dispersos (zona 999), con cierre de rendijas de 5 m.
- Resultado: 30,14 km², 166 648 habitantes, cuadrícula de 784 × 955 con 195 824 celdas.
- Limitaciones: es una delimitación **estadística**, no jurídica; incluye tramos de río y estuario; no incluye Tachina ni los núcleos de parroquias rurales. El archivo descargado no declara licencia y el INEC pide un acuerdo de uso para su cartografía: revísalo antes de publicar.

### Comparación con el trazo a mano

| | Área |
|---|---:|
| Área censal INEC | 30,14 km² |
| Trazo a mano | 50,14 km² |
| Parte del INEC cubierta por el trazo | 84,6 % |
| Área INEC fuera del trazo | 4,65 km² |
| Área del trazo que no es INEC | 24,65 km² |

Imagen: `datos/comparacion_perimetros.png`.

## 2. Inventario histórico de inundaciones

- Origen: *Registro Histórico de Eventos Peligrosos 2010-2020*, créditos **Secretaría de Gestión de Riesgos (SGR, 2023)**, publicado por Esri en [este servicio](https://ags.esri.co/arcgis/rest/services/LivingAtlas/REGISTRO_HISTORICO_EVENTOS_PELIGROSOS/MapServer/0).
- Condiciones: información pública; obliga a citar la fuente; sin garantía de integridad, actualidad ni precisión.
- Selección: `EVENTO = 'INUNDACIÓN'` en el rectángulo de la zona. No se descargan nombres de personas.

| | Rectángulo | Área INEC | Trazo |
|---|---:|---:|---:|
| Registros | 123 | 83 | 88 |

### Calidad (revisar antes de modelar)

Cifras dentro del trazo (88 registros, del 1 de marzo de 2010 al 14 de julio de 2023):

- Hay **63 lugares separados al menos 100 m**. Esa es la cifra útil para entrenar, no 88.
- Una misma coordenada se repite 8 veces; puede ser un punto genérico.
- Hay 8 posibles duplicados (misma fecha y lugar).
- 30 registros son de 2023; no hay ninguno de 2018. El título dice 2010-2020, pero llega a 2023.
- 83 se atribuyen a lluvias. No se distingue bien entre inundación pluvial y fluvial.
- Cada punto es la ubicación reportada, **no la extensión** inundada. La precisión de las coordenadas varía.
- Que un lugar no tenga registro **no demuestra** que no se inunde: condiciona el muestreo de celdas negativas.

Es una base utilizable pero pequeña. Para mejorarla: pedir a la SGR los registros posteriores a julio de 2023 y revisar los puntos con personal que conozca los barrios.

### Otras fuentes encontradas

| Fuente | Estado |
|---|---|
| [Zenodo 4662886](https://zenodo.org/records/4662886): 4 967 registros nacionales 2007-2020 con coordenadas (DesInventar y SGR) | **Acceso restringido.** Exige un acuerdo que prohíbe publicarlo, guardarlo en servidores públicos o **cargarlo en plataformas SIG en línea**. Si lo obtienes, no lo subas a GeoFlood sin autorización expresa |
| [Susceptibilidad a inundaciones, SNGRE 2019](https://arcgis.esri.co/gis/rest/services/ONG/Susceptibilidad_a_inundaciones/FeatureServer) | CC BY-NC-SA 3.0. No descargada. Sirve para comparar resultados, no como etiquetas de entrenamiento |
| [Informes de situación de la SGR](https://www.gestionderiesgos.gob.ec/informes-de-situacion-actual-por-eventos-adversos-ecuador/) | Reportes en texto o PDF, útiles para verificar eventos recientes |

## 3. Vías y cauces

- Origen: OpenStreetMap mediante Overpass. Rectángulo: S 0,86775 · O −79,74462 · N 1,01329 · E −79,61618 (unos 2 km alrededor del trazo).
- Red vial: vías transitables por vehículos; sin senderos, escaleras ni ciclovías. 992 km en total.
- Cauces: ríos, esteros, drenes y zanjas, más los polígonos de agua de tipo río. 148 km de líneas.
- Limitaciones: cartografía colaborativa, con completitud desigual, en especial en drenajes menores.

## Solicitudes sugeridas

Completa los datos entre corchetes.

### Al GAD Municipal de Esmeraldas (Planificación o Avalúos y Catastros)

> Asunto: Solicitud del límite urbano vigente en formato geográfico
>
> Soy [nombre], estudiante de [institución]. Desarrollamos un proyecto académico sobre susceptibilidad a inundaciones en la ciudad de Esmeraldas. Solicito, en formato Shapefile o GeoPackage y con su sistema de referencia, el límite urbano vigente (artículo 24, anexo b, de la ordenanza del PDOT y PUGS) y, de existir, la capa de zonas inundables. Pido además la fecha de vigencia y las condiciones de uso y publicación.
>
> Atentamente, [nombre, contacto]

### A la Secretaría de Gestión de Riesgos

> Asunto: Solicitud de registros de inundaciones en el cantón Esmeraldas
>
> Soy [nombre], estudiante de [institución]. Para un proyecto académico solicito el registro de eventos de inundación del cantón Esmeraldas desde 2010 hasta la fecha, con fecha, coordenadas, precisión de la ubicación, causa y, si existen, polígonos de las áreas afectadas. Pido indicar las condiciones de uso, incluido si pueden almacenarse en una plataforma web con acceso restringido.
>
> Atentamente, [nombre, contacto]

## 4. Modelo digital de elevación

- Archivo: `datos/elevacion/ALOS_PALSAR_RTC_AP_24566_F0000_dem_recorte_12_5m.tif` (2 385 × 2 556, 1,4 MB, EPSG:32617).
- Origen: ASF DAAC, ALOS PALSAR RTC de alta resolución, escena `AP_24566_FBD_F0000_RT1` (adquirida el 4 de septiembre de 2010). Cubre el 100 % del rectángulo con margen de 10 km.
- Proceso: recorte sin remuestreo del archivo `.dem.tif`.

**Condiciones de uso** (texto de los metadatos de la escena, resumido): solo para investigación; **sin uso comercial** de los datos ni de productos derivados; **no se reproducen ni distribuyen a terceros**, salvo entre miembros nombrados del equipo de investigación u otros investigadores con un acuerdo similar. Hay que identificar que los datos fueron procesados por Alaska Satellite Facility. Atribución: *Includes Material © JAXA/METI*.

Consecuencias para el proyecto (a confirmar con el docente o responsable):

- No subir el archivo a GitHub ni compartirlo fuera del equipo.
- En GeoFlood queda en almacenamiento privado: dar cuentas solo a miembros del equipo. Verificar que alojarlo en un servicio en la nube sea compatible con esas condiciones.
- Si resultan incompatibles, usar un modelo de elevación con licencia abierta (por ejemplo, Copernicus DEM de 30 m) y documentar el cambio respecto a la ERS.

**Características que declarar:**

- No tiene detalle real de 12,5 m: es un modelo existente remuestreado y modificado para la corrección del radar. ASF indica que no sustituye a un modelo de elevación convencional.
- Las alturas son **elipsoidales**: en este recorte el mar queda hacia los 13-14 m. No afecta de forma apreciable a la pendiente; sí a la elevación como variable absoluta.
- El valor 0 está declarado como NoData; no hay ningún 0 en el recorte. Hay un 0,01 % de celdas negativas (mínimo −80 m), probablemente artefactos fuera del área urbana (en el perímetro: de 1 a 234 m).
- La cuenca del río Esmeraldas es mucho mayor que el recorte: la acumulación de flujo del cauce principal no puede calcularse con estos datos.

## 5. Sentinel-2

- Archivo para importar: `datos/sentinel2/2026-05-03/S2_2026-05-03_B04_B08_B11_reflectancia_10m.tif` (1 080 × 1 294 × 3 bandas, 5,2 MB, EPSG:32617, 10 m).
- Escena: `S2C_T17NPB_20260503T155220_L2A`, nivel L2A, línea base de procesamiento 05.12, del 3 de mayo de 2026.
- Distribución: catálogo [Earth Search](https://earth-search.aws.element84.com/v1) (Element 84), datos abiertos en AWS. No requiere cuenta.
- Selección: de 252 escenas entre mayo y noviembre de 2026, es la que tiene mayor proporción del área urbana clasificada como despejada (99,9 %), confirmada visualmente.
- Proceso: reflectancia = (DN − 1000) / 10000; se guarda reflectancia × 10000 en `uint16`. Nubes, sombras y píxeles sin dato según la banda SCL (solo se conservan las clases 4, 5, 6 y 7) quedan como NoData 0. B11 (20 m) se llevó a 10 m por vecino más cercano. Las bandas originales están en `bandas_originales/`.
- Cobertura tras normalizar a 12,5 m sobre el área del INEC: 99,87 %.
- Atribución: *Contiene datos Copernicus Sentinel modificados 2026*.
- Limitaciones: una sola fecha, al final de la temporada de lluvias; representa la cobertura de ese día. La imagen es posterior a todos los registros del inventario (hasta julio de 2023).

**Cuidado con la colección:** en `sentinel-2-c1-l2a` los valores incluyen el desfase de +1000; en `sentinel-2-l2a` ya está restado, aunque sus metadatos sigan declarándolo. Aquí se usó la primera.

## Máscara de agua (para el modelo)

Archivo: `datos/sentinel2/2026-05-03/bandas_originales/SCL.tif` (clasificación de escena de la misma imagen Sentinel-2, 20 m).

| Campo | Valor |
|---|---|
| Tipo de capa | Máscara de agua |
| Nombre | `Agua Sentinel-2 SCL 2026-05-03` |
| Fuente | `Copernicus Sentinel-2 L2A (Earth Search, AWS)` |
| Fecha | 2026-05-03 |
| Condiciones de uso | `Datos abiertos Copernicus. Contiene datos Copernicus Sentinel modificados 2026.` |

## 6. Precipitación (INAMHI)

Revisado el 28 de noviembre de 2026. **No se ha importado ningún dato de lluvia.** El INAMHI cubre meteorología e hidrología: el límite urbano y los registros de inundaciones se piden al GAD y a la SGR.

| Producto público | Qué contiene | Limitación |
|---|---|---|
| [Anuarios meteorológicos](https://www.inamhi.gob.ec/biblioteca/) | Lluvia mensual por estación. En 2011: M0153, M0269, M0441 y M0444; en 2012: M0441 y M0444 | La biblioteca lista de 1971 a 2013; los registros de inundación llegan a 2023 |
| [Visor hidrometeorológico](https://inamhi.gob.ec/info/) | Estaciones que transmiten lluvia: H5033 Esmeraldas en San Mateo (a unos 8 km) y M0444 Teaone-Tabiazo (a unos 17 km) | La consulta de series solo acepta peticiones del propio visor. No se confirmó desde qué año hay datos ni si permite exportarlos |
| Mapa de isoyetas 1985-2015 (biblioteca, geodatabase en RAR) | Zonas de lluvia media anual | Incoherente en la ciudad (ver abajo) |
| [Predicción climática](https://servicios.inamhi.gob.ec/clima/) | Rásteres de pronóstico estacional | Son pronósticos, no observaciones |

- Las estaciones dentro de la ciudad (M0058 Tachina y M0269 Las Palmas) figuran sin transmisión; el visor solo les lista evaporación y nubosidad, con último dato de 1988 y 1999.
- El mapa de isoyetas asigna entre 800 y 2 200 mm dentro del área urbana, y de 2 100 a 2 300 mm en Las Palmas y Tachina. El anuario de 2011 registra 281,5 mm en Las Palmas, y otros documentos dan entre 587 y 777 mm anuales en Tachina. **No usarlo sin que el INAMHI lo confirme.**
- Anuario 2011 (mm anuales): M0269, 281,5; M0441, 402,8; M0444, 504,9. Anuario 2012: M0441, 728,8; M0444, 1 176,7.
- No se encontraron condiciones de uso publicadas.
- La biblioteca del INAMHI tiene enlaces publicitarios ajenos insertados (apuestas): no abrirlos.

### Solicitud sugerida al INAMHI

> Asunto: Solicitud de series de precipitación de estaciones cercanas a la ciudad de Esmeraldas
>
> Soy [nombre], estudiante de [institución]. Para un proyecto académico sobre susceptibilidad a inundaciones solicito la precipitación diaria, desde 2010 hasta la fecha, de las estaciones M0058, M0269, M0441, M0444 y H5033, con sus coordenadas, periodo disponible, vacíos y control de calidad. Pido además confirmar qué mapa de isoyetas es válido para la ciudad y las condiciones de uso y publicación.
>
> Atentamente, [nombre, contacto]

## Pendiente

Precipitación (y, en su caso, Sentinel-1).
