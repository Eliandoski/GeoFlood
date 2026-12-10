# Auditoría espacial y verificación de datos (segunda fase)

9 de diciembre de 2026. Fase de investigación: **no se modificaron datos de entrenamiento ni de prueba, no se cambió ninguna coordenada y no se reentrenó**. Tampoco se calculó la probabilidad del modelo en los lugares nuevos.

## Conclusiones

1. **Se ubicaron 5 de los 8 lugares pendientes.** Faltan La Florida, La Tormenta y Erlinda Klinger.
2. **No hay ninguna observación negativa verificada.** Ninguna fuente afirma que una calle o sector permaneciera sin agua.
3. **27 de los 123 registros tienen una coordenada dudosa**, la mayoría porque la fuente original usa puntos de relleno o de zona.
4. **Ningún lugar nuevo es independiente** si se exige 1 km de distancia, que es donde las variables dejan de parecerse.

## 1. Georreferenciación

| Lugar | Latitud | Longitud | Método y fuente | Precisión | Confianza | Observaciones |
|---|---|---|---|---|---|---|
| Parada 9 | 0.97846 | -79.6551 | Parada de bus «Parada 9», av. Libertad (OpenStreetMap node/4699530721) | Punto de referencia; ±200 m | Media | La numeración de paradas de la av. Libertad también figura en el registro SGR. La nota no dice a qué distancia de la parada se inundó. |
| Unidos Somos Más | 0.92851 | -79.66571 | Registro SGR, eventos 13688 y 20435 (deslizamiento y socavamiento) | Dos puntos oficiales a 5 m entre sí | Media-alta | Ubica el barrio, no la calle inundada en 2026. |
| El Embudo | 0.98617 | -79.65803 | Mediana de 6 eventos SGR con ese nombre | Ubicación aproximada; mitad de los puntos a 236 m o menos, máximo 420 m | Media | — |
| El Regocijo | 0.9851 | -79.6646 | Mediana de 12 eventos SGR con ese nombre | Centroide del sector; mitad a 217 m o menos, máximo 1435 m | Media-baja | Sector extenso, en parte alto. |
| El Cabezón | 0.94109 | -79.65182 | Mediana de 4 eventos SGR con ese nombre | Ubicación aproximada; mitad a 272 m o menos, máximo 1748 m | Baja | No se sabe qué tramo de la ribera se desbordó. |

Sin ubicar:

| Lugar | Estado | Qué se encontró |
|---|---|---|
| La Florida | Sin coordenadas disponibles | No figura en el registro SGR, OpenStreetMap, GeoNames ni Nominatim. Una nota municipal podría describirlo, pero el servidor respondió error 503 y no se pudo leer. |
| La Tormenta | Sin coordenadas disponibles | La SNGR lo agrupa con Gatazo y 50 Casas (parroquia Simón Plata Torres). Ninguna fuente cartográfica lo ubica. |
| Erlinda Klinger | Sin coordenadas disponibles | El registro SGR lo tiene como «Herlinda Klinger», pero en un punto de relleno (0,95726; −79,69278), que no sirve. |

## 2. Observaciones negativas (evento del 5 de diciembre)

`observaciones_negativas_verificadas.csv` está **vacío** a propósito. No se encontró ningún informe, mapa ni nota que diga qué quedó seco.

Estado de los sectores según las fuentes (nivel de sector, no de calle):

| Sector | Categoría | Evidencia | Fuentes |
|---|---|---|---|
| 50 Casas | AGUA INGRESÓ A VIVIENDAS | Vecinos subidos a los techos | F01, F02 |
| Los Mangos, La Propicia 1, 2 y 4, 24 de Mayo (en conjunto) | AGUA INGRESÓ A VIVIENDAS | 20 casas afectadas y personas evacuadas; dato del grupo, no por calle | F03, F04 |
| Gatazo, La Tormenta | DESCONOCIDO (inundado, sin detalle de viviendas) | «Inundación de varios sectores» | F03, F05 |
| Tolita 1 (zonas bajas) | DESCONOCIDO (inundado, sin detalle de viviendas) | Una familia salió ante el avance del agua | F01 |
| Unidos Somos Más, 31 de Mayo, La Victoria, La Concordia | DESCONOCIDO (nombrados como afectados) | Mención en una lista | F01 |

No se asignó ningún lugar a «sin acumulación de agua» ni a «agua superficial sin afectar viviendas».

**Indicios, que no son observaciones negativas.** Un edificio usado como albergue probablemente no tenía agua en su interior, pero ninguna fuente lo afirma, y no dice nada de la calle:

| Lugar | Latitud | Longitud | Qué se sabe | Fuentes |
|---|---|---|---|---|
| Unidad Educativa Camilo Borja, San Rafael (Julio Plaza Ledesma y 5 de Agosto) | 0.91684 | -79.68821 | Albergue en uso del 5 al 7/12 (17 familias) | F05 |
| Unidad Educativa Margarita Cortés | 0.95917 | -79.65151 | Albergue abierto desde el 3/10 y en uso el 7/12 | F05, F06 |

Pueden servir como puntos a confirmar en campo. OpenStreetMap tiene dos entradas de la unidad Margarita Cortés separadas unos 300 m; se usó la del edificio.

## 3. Auditoría de coordenadas históricas

La coordenada del inventario coincide con la geometría original de la SGR (diferencia máxima 0 m en los registros dudosos): **el problema está en la fuente**, no en nuestra descarga. No se tiene la ubicación correcta, así que no se cambió nada.

Coordenadas compartidas por muchos eventos distintos (todos los tipos, rectángulo de la ciudad):

| Latitud | Longitud | Interpretación | Eventos | Tipos de evento | Inundaciones del inventario |
|---|---|---|---|---|---|
| 0.95726 | -79.69278 | Punto de relleno | 61 | 13 | 14 |
| 0.94021 | -79.6673 | Punto de relleno | 61 | 7 | 8 |
| 0.97654 | -79.6612 | Probable punto de zona | 28 | 5 | 1 |
| 0.91047 | -79.69098 | Probable punto de zona | 35 | 5 | 0 |
| 0.98665 | -79.65534 | Probable punto de zona | 16 | 7 | 1 |

Los dos puntos de relleno reúnen sismos, un tsunami, una sequía y sectores de otros cantones.

Registros dudosos: 22 en puntos de relleno, 2 en puntos de zona, 1 con evidencia alta y 2 con evidencia media. Detalle en `coordenadas_historicas_dudosas.csv`.

- **48257 «La Propicia #2»:** los otros 19 eventos sgr con «propicia» (fuera de puntos de relleno) quedan a unos 6,6 km.
- **267 y 1288:** están en un punto de relleno.

**Efecto en el modelo:** varios registros en el mismo punto cuentan como una sola celda positiva, y parte de los dudosos cae fuera del área válida. De los 27, 13 entran en el modelo y **6 de las 77 celdas positivas (8 %) vienen solo de ellos**. Lo que se pierde es la ubicación real de esas inundaciones. Retirarlos y medir el cambio sería un análisis nuevo, que debe declararse antes.

## 4. Independencia espacial

Correlación mediana de las 10 variables del modelo entre dos celdas, según la distancia: **0,66 a 250 m, 0,45 a 500 m, 0,17 a 1 km y -0,05 a 2 km**. Además, la distancia típica entre una celda positiva y su vecina es de 214 m. Los 250 m de la franja del modelo no garantizan independencia.

| Lugar | Registro más cercano (m) | Registros a 500 m | Registros a 1 km | Positivas en su bloque de 1 km | Parecido ambiental (0-100) | ¿Independiente? |
|---|---|---|---|---|---|---|
| Terminal Terrestre | 210 | 2 | 15 | 2 | 95 | No |
| Redondel del Pescador | 160 | 10 | 15 | 6 | 92 | No |
| Bajada de Multiplaza | 206 | 2 | 16 | 4 | 84 | No |
| Gran Colombia y Kennedy | 25 | 12 | 14 | 6 | 74 | No |
| Costa Verde | 415 | 5 | 6 | 1 | 49 | No |
| Unidos Somos Más | 53 | 3 | 12 | 5 | 92 | No |
| El Embudo | 103 | 11 | 14 | 6 | 76 | No |
| El Regocijo | 508 | 0 | 2 | 0 | 23 | Parcial |
| El Cabezón | 949 | 0 | 2 | 2 | 5 | Parcial |
| Parada 9 | 313 | 2 | 16 | 6 | 97 | No |

«Parecido ambiental»: porcentaje de celdas de la ciudad que se parecen **menos** que este lugar a alguna celda positiva. Un valor alto significa que el modelo ya vio un sitio casi igual.

El registro más cercano a «Gran Colombia y Kennedy» (25 m) es el 48257, de coordenada dudosa.

«Independiente»: sí a 1 km o más; parcial entre 500 m y 1 km; no por debajo. Es una guía, no una prueba estadística. El Cabezón queda cerca del límite, pero su ubicación es de confianza baja.

## 5. Entregables

En `datos/investigacion_2026-12-09/` (no se versiona; conviene respaldarlo):

- `lugares_nuevos_georreferenciados.csv`
- `observaciones_negativas_verificadas.csv` (solo encabezado)
- `estado_5_diciembre.csv`
- `coordenadas_historicas_dudosas.csv`
- `registro_de_fuentes.csv`, con copias en `fuentes/` y su huella SHA-256

Los cinco lugares de la primera fase están en [la búsqueda de eventos](investigacion-eventos-2024-2026.md).

## Siguiente paso

Un recorrido o una encuesta a vecinos, empezando por las dos unidades educativas y las calles cercanas a 50 Casas y La Propicia: qué se inundó y qué no el 5 de diciembre, con la ubicación en el teléfono. La memoria de los vecinos se pierde pronto.
