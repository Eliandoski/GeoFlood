# Búsqueda de eventos de inundación 2024-2026 en Esmeraldas

Hecha el 9 de diciembre de 2026 con fuentes en línea. **Nada de esto se ha incorporado al entrenamiento ni a la prueba**, y no se calculó la probabilidad del modelo en estos lugares, para que puedan servir en una prueba futura declarada de antemano.

## Resumen

- **No se encontró ninguna observación NO_INUNDADO_CONFIRMADO.** Ningún informe, mapa ni nota dice qué calles quedaron secas. Que un lugar no se mencione no cuenta.
- **No hay mapa satelital de la ciudad.** La activación de Copernicus de diciembre (EMSR939) cubre San Vicente, en Manabí.
- **Hay lugares nuevos, pero pocos se pueden ubicar.** Solo 5 tienen coordenadas, y de ellos solo Costa Verde está a más de 250 m de un registro de entrenamiento (la franja que exige la prueba), con evidencia débil (calles, centroide del sector).
- Se ubicó con OpenStreetMap; no se revisaron geoportales municipales ni oficiales para las coordenadas.
- INUNDADO_CONFIRMADO significa que un informe oficial o un medio afirma la inundación; varios tienen una sola fuente.

## Hallazgos

La columna Clasificación junta la comparación con los datos existentes y el estado observado. La misma tabla está en `datos/investigacion_2026-12-09/hallazgos.csv` (no se versiona).

| ID | Sector | Parroquia | Calle | Fecha | Tipo de evento | Clasificación | Latitud | Longitud | Precisión espacial | Fuente | URL | Observaciones |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H01 | Terminal Terrestre | No indicada | Terminal Terrestre Esmeraldas | 2026-03-02 | Desbordamiento de desfogue e ingreso al edificio | NUEVO / INUNDADO_CONFIRMADO | 0.93374 | -79.67078 | Coordenada del lugar (edificio, OpenStreetMap way/412720461) | La Hora, 3/3/2026; Extra, 2/3/2026 | [1](https://www.lahora.com.ec/esmeraldas/graves-danos-materiales-tras-inundaciones-20260303-0003.html) [2](https://www.extra.ec/noticia/ecuador/torrencial-lluvia-causa-estragos-esmeraldas-lunes-2-marzo-148048.html) | Dos medios. A 210 m de un registro de entrenamiento (Codesa). |
| H02 | Redondel del Pescador | No indicada | Redondel del Pescador Artesanal | 2026-12-09 | Vía anegada | NUEVO / INUNDADO_CONFIRMADO | 0.98279 | -79.65359 | Coordenada del lugar (OpenStreetMap way/413189486) | El Comercio (ECU 911), 9/12/2026 | [1](https://www.elcomercio.com/actualidad/ecuador/fuertes-lluvias-inundan-calles-esmeraldas-sectores-afectados/) | Cámara del ECU 911. A 160 m de un registro de entrenamiento. |
| H03 | Bajada de Multiplaza | No indicada | Bajada junto al centro comercial Multiplaza | 2026-03-02 | Casas inundadas | NUEVO / INUNDADO_CONFIRMADO | 0.97649 | -79.65317 | Ubicación aproximada (centro comercial, no la bajada) | La Hora, 3/3/2026; Extra, 2/3/2026 | [1](https://www.lahora.com.ec/esmeraldas/graves-danos-materiales-tras-inundaciones-20260303-0003.html) [2](https://www.extra.ec/noticia/ecuador/torrencial-lluvia-causa-estragos-esmeraldas-lunes-2-marzo-148048.html) | Requiere marcar la calle exacta. A 206 m de un registro. |
| H04 | Gran Colombia y Kennedy | No indicada | Gran Colombia y Av. Kennedy | 2026-01-31 a 2026-02-02 | Emergencia por inundación | NUEVO / INUNDADO_CONFIRMADO | 0.98614 | -79.654 | Ubicación aproximada (el cruce no figura en OpenStreetMap) | El Universo, 2/2/2026 | [1](https://www.eluniverso.com/noticias/ecuador/lluvias-intensas-provocan-emergencias-por-inundaciones-en-esmeraldas-y-riobamba-nota/) | Una sola ubicación, no dos. A 25 m de un registro de entrenamiento. |
| H05 | Costa Verde | No indicada | — | 2024-02-06 | Calles inundadas; viviendas amenazadas | NUEVO / INUNDADO_CONFIRMADO | 0.89348 | -79.71722 | Centroide del sector | Extra, 6/2/2024 | [1](https://www.extra.ec/noticia/provincias/esmeraldas-barrios-sur-quedaron-inundados-lluvias-vez-98919.html) | Confirma calles, no casas. A 415 m del registro más cercano. |
| H06 | La Florida | No indicada | — | 2026-03-02 | Casas inundadas | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | La Hora, 3/3/2026; Extra, 2/3/2026 | [1](https://www.lahora.com.ec/esmeraldas/graves-danos-materiales-tras-inundaciones-20260303-0003.html) [2](https://www.extra.ec/noticia/ecuador/torrencial-lluvia-causa-estragos-esmeraldas-lunes-2-marzo-148048.html) | No es La Floresta. |
| H07 | Parada 9 | No indicada | — | 2026-03-02 | Casas inundadas | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | La Hora, 3/3/2026 | [1](https://www.lahora.com.ec/esmeraldas/graves-danos-materiales-tras-inundaciones-20260303-0003.html) | El registro histórico tiene Parada 12, que es otro lugar. |
| H08 | La Tormenta | Simón Plata Torres | — | 2026-12-05 | Inundación por lluvias | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | SNGR, informe N.º 82, 5/12/2026 | [1](https://www.gestionderiesgos.gob.ec/wp-content/uploads/2026/12/Informe_de_Situacion_Lluvias_El_Nino_No_82_Esmeraldas_05_12_2026_10H00.pdf) | Fuente oficial. |
| H09 | Unidos Somos Más | No indicada | — | 2026-12-05 | Inundación (ríos Teaone y Esmeraldas) | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | El Universo, 5/12/2026 | [1](https://www.eluniverso.com/comunidad/ecuador/cuatro-cantones-de-esmeraldas-afectados-por-inundaciones-y-deslizamientos-de-tierra-bomberos-y-marinos-ayudan-en-evacuaciones-nota/) | Una sola fuente. |
| H10 | Erlinda Klinger | No indicada | — | 2026-01-31 a 2026-02-02 | Emergencia por inundación | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | El Universo, 2/2/2026 | [1](https://www.eluniverso.com/noticias/ecuador/lluvias-intensas-provocan-emergencias-por-inundaciones-en-esmeraldas-y-riobamba-nota/) | Faltaba en la lista preliminar. |
| H11 | El Embudo | No indicada | — | 2026-12-09 | Calle con agua, lodo y piedras | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | El Comercio (ECU 911), 9/12/2026 | [1](https://www.elcomercio.com/actualidad/ecuador/fuertes-lluvias-inundan-calles-esmeraldas-sectores-afectados/) | Puede incluir arrastre de ladera. |
| H12 | El Regocijo | No indicada | — | 2026-12-09 | Vía anegada | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | El Comercio (ECU 911), 9/12/2026 | [1](https://www.elcomercio.com/actualidad/ecuador/fuertes-lluvias-inundan-calles-esmeraldas-sectores-afectados/) | — |
| H13 | El Cabezón | 5 de Agosto | — | 2025-04-10 | Desbordamiento del río Esmeraldas | NUEVO / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | SNGR, informe N.º 17, 11/4/2025 | [1](https://www.gestionderiesgos.gob.ec/wp-content/uploads/2025/04/Informe-de-Situacion-Por-Lluvias-No_17-Esmeraldas_11_04_2025.pdf) | Confirmado con inspección. En 2026-02 hubo allí un deslizamiento: es otro evento. |
| H14 | El Palmar | Esmeraldas | — | 2026-02-04 | Viviendas inundadas | REQUIERE_VERIFICACION / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | SNGR, informe N.º 04, 26/2/2026 | [1](https://www.gestionderiesgos.gob.ec/wp-content/uploads/2026/02/Informe-de-Situacion-Por-Lluvias-No_04-Esmeraldas_26_02_2026_07H30.pdf) | No está claro qué sector urbano es. |
| H15 | Torre Fuerte, 2 de Noviembre, Nuevo Amanecer del Pacífico, Los Almendros, Los Albergues, Miraflores | No indicada | — | 2026-12-05 | Barrios anegados | REQUIERE_VERIFICACION / DESCONOCIDO | — | — | Sin coordenadas disponibles | Ecuavisa, 5/12/2026 | [1](https://www.ecuavisa.com/ecuador/inundaciones-esmeraldas-rios-desbordados-desaparecidos-muertos-20261205-0018.html) | La frase sigue a una sobre Atacames: probablemente no son de la ciudad de Esmeraldas. |
| H16 | Isla San Juan, Nuevo Majua, El Treinta | No indicada | — | 2026-11-27 | Posible afectación anunciada | REQUIERE_VERIFICACION / DESCONOCIDO | — | — | Sin coordenadas disponibles | Extra, 27/11/2026 | [1](https://www.extra.ec/noticia/ecuador/creciente-rio-esmeraldas-inunda-tres-islas-mantiene-alerta-provincia-169188.html) | La nota dice que podrían afectarse, no que se inundaron. |
| H17 | Chaflú y Tahígue | Chinca (rural) | — | 2026-09-21 | Desbordamiento del estero Chaflú | FUERA_DEL_AREA / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | SNGR, informe N.º 08, octubre 2026 | [1](https://www.gestionderiesgos.gob.ec/wp-content/uploads/2026/10/Informe-de-Situacion-Por-Lluvias-No_8_Esmeraldas_05_01_2026_15h00.pdf) | Recintos rurales. |
| H18 | Tabiazo y Carlos Concha | Parroquias rurales | — | 2026-12-05 | Desbordamiento del río Teaone | FUERA_DEL_AREA / INUNDADO_CONFIRMADO | — | — | Sin coordenadas disponibles | SNGR, informe N.º 82, 5/12/2026 | [1](https://www.gestionderiesgos.gob.ec/wp-content/uploads/2026/12/Informe_de_Situacion_Lluvias_El_Nino_No_82_Esmeraldas_05_12_2026_10H00.pdf) | — |

## Descartados por duplicación

| Lugar | Fecha del reporte | Ya está en | Nota |
|---|---|---|---|
| Lucha de los Pobres | 2024-01-30 | Entrenamiento | La lista preliminar lo daba como nuevo |
| La Guacharaca | 2026-03-02 | Entrenamiento | Se daba como nuevo. La Hora habla de casas inundadas; Extra, de deslizamiento |
| Calles Sucre y Manabí | 2026-02 | Entrenamiento | Es un cruce; «calle Manabí» no es un lugar aparte |
| Calle Olmedo entre Mejía y Salinas; Av. Pedro Vicente Maldonado | 2025-02-28 | Entrenamiento | Lluvia en el centro |
| 50 Casas, Gatazo, Codesa, Los Mangos, 24 de Mayo, La Propicia 1, 2 y 4 | 2026 | Entrenamiento | — |
| 15 de Marzo, Bellavista Norte, Las Palmas | 2026 | Entrenamiento | — |
| Islas Luis Vargas Torres, Roberto Luis Cervantes, Prado y Piangüapí | 2026-11 y 12 | Entrenamiento | — |
| La Victoria, La Concordia, 31 de Mayo | 2026-12-05 | Prueba | — |
| Tolita 1, La Primavera | 2024 y 2026 | Entrenamiento y prueba | — |

## Descartados por no ser inundación

| Lugar | Fecha | Motivo |
|---|---|---|
| 20 de Noviembre, Mina de Piedra Alto, Club Unión | 2026-03 | Deslizamiento de lodo y piedras |
| Santas Vainas, El Cabezón | 2026-02 | Deslizamiento |
| La Cocoi (parte alta) | 2026-03 | Riesgo señalado, sin evento |
| Los Girasoles | 2026-12-05 | Una familia se refugió allí; no prueba que no se inundara |

## Correcciones a la lista preliminar

- Lucha de los Pobres y La Guacharaca **ya estaban** en el registro histórico.
- «Calle Manabí» es el cruce Sucre y Manabí, ya registrado. «Gran Colombia» y «Kennedy» son una sola ubicación.
- El enlace de El Universo de diciembre daba error 404; el correcto es el de la tabla de fuentes (H09).
- El archivo del informe N.º 08 lleva «05_01_2026» en el nombre, pero su contenido es de septiembre y octubre de 2026.

## Posibles errores en los datos de entrenamiento

No se cambió nada. Conviene revisarlos antes del próximo entrenamiento:

| Registro | Fecha | Rótulo | Problema |
|---|---|---|---|
| 48257 | 2021-03-01 | La Propicia #2 | Está a 6,5 km de los otros registros de La Propicia, junto a Gran Colombia y Kennedy |
| 267 | 2010-03-07 | Isla Prado, Vargas Torres, Propicia I y II, El Arenal | Un solo punto para varios sectores separados |
| 1288 | 2011-01-20 | Codesa (ribera del río Esmeraldas) | Mismo punto que el 267, a 3,6 km de los otros de Codesa |

## Qué falta para que sirva

1. Coordenadas de La Florida, Parada 9, La Tormenta, Unidos Somos Más, Erlinda Klinger, El Embudo, El Regocijo y El Cabezón: alguien que conozca la ciudad puede marcarlas.
2. Calles que **no** se inundaron el 5 de diciembre cerca de las que sí. Todavía se puede preguntar a los vecinos, mientras lo recuerdan.
