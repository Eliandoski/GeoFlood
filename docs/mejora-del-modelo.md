# Cómo mejorar el modelo: evidencia y opciones

Investigación del 28 de noviembre de 2026. El modelo principal obtiene **AUC-ROC 0,652 y Brier 0,256** en cinco particiones espaciales; la ERS pide **≥ 0,92 y ≤ 0,10** (RNF-CAL-002).

## Conclusiones

1. Con los datos y variables actuales la meta **no es alcanzable**.
2. Añadir **más registros del mismo tipo** no mostró mejora en el rango disponible.
3. No se encontró un **mapa oficial** ni una **fuente satelital** que cubra el área urbana.
4. Se probó añadir la variable HAND y cambiar el terreno por FABDEM: **ninguno mejoró** el modelo (secciones 7 y 8).
5. El siguiente paso útil son **registros que describan zonas**, inundadas y no inundadas (sección 16). **No garantiza llegar a 0,92.**

## 1. ¿Es realista la meta?

| Referencia | AUC-ROC | Advertencia |
|---|---:|---|
| Nuestro modelo, bloques separados | 0,652 (± 0,087, 95 %) | Brier 0,256 |
| Nuestro modelo, partición aleatoria (diagnóstico) | 0,735 | Brier 0,214. Es más optimista y la ERS no la admite |
| Revisión de 200 estudios: partición aleatoria (118) | 0,934 | Media entre estudios muy distintos [1] |
| Revisión: bloques espaciales (26) | 0,886 | Los autores la llaman una ilustración aproximada [1] |
| Mapa nacional del MAG 2024 | 0,859 | Los registros de la SGR se usaron también para ajustar el método: no es independiente [3] |

Incluso evaluando de la forma más favorable, nuestro modelo queda lejos. La meta de la ERS supera además la media publicada para bloques espaciales.

## 2. ¿Ayudarían más registros?

Diagnóstico con la misma partición espacial, entrenando con una parte de los registros (5 submuestreos por punto):

| Registros para entrenar | AUC-ROC |
|---:|---:|
| unos 17 | 0,647 ± 0,053 |
| unos 26 | 0,654 ± 0,059 |
| unos 34 | 0,651 ± 0,059 |
| unos 43 | 0,652 ± 0,059 |

La curva es plana: el límite parece estar en **lo que dicen las variables y la calidad de los registros**, más que en su número. Alcance: solo hasta 43 registros de entrenamiento y con hiperparámetros fijos; no dice qué pasaría con registros mejores.

Esto **corrige** la recomendación anterior de pedir sobre todo más registros.

## 3. Fuentes descartadas

**Mapa oficial de susceptibilidad del MAG (2024), 1:25 000** [2][3]. Descarga directa, CC BY-NC-SA 4.0. Su informe indica que las zonas «no aplicables» corresponden a **áreas pobladas**, cuerpos de agua, eriales e infraestructura. Sobre nuestra área evaluada: 84,5 % «no aplicable», 14,4 % sin susceptibilidad y 1 % media o alta; **72 de las 75 celdas con registro** caen en «no aplicable». No sirve para comparar ni como variable en la ciudad.

**Inundaciones por radar satelital (Copernicus GFM, Sentinel-1)** [4]. Acceso libre desde 2015. En 67 imágenes que cubrían la ciudad, entre un día antes y seis después de 41 fechas con registros: **ninguna celda urbana detectada como inundada**. El radar está excluido en el **74 %** del área (63 de 83 registros caen allí); el manual excluye zonas urbanas y de vegetación densa.

## 4. Opciones para mejorar

| Opción | Qué se obtiene | Quién | Estado |
|---|---|---|---|
| **HAND** (altura sobre el drenaje más cercano) | Variable de inundación calculable con el DEM actual. Un estudio de inundación de vías la halló entre las más influyentes [8] | Desarrollo | Probada el 28 de noviembre: **no mejoró** (sección 7) |
| **Modelo digital de terreno del MAG / SigTierras** [5][6] | Terreno de 4 m en la Costa (10 m por descarga, según su ficha), licencia CC BY-SA. Resolvería además la restricción del DEM actual | Equipo: la descarga pide usuario; la resolución completa se solicita | Sin descargar ni evaluar; el sitio de SigTierras no respondió el 28 de noviembre |
| **FABDEM**, terreno abierto de 30 m sin edificios ni árboles [12][13] | Alternativa de descarga directa, CC BY-NC-SA 4.0 | Desarrollo | Probado el 28 de noviembre: **no mejoró** (sección 8) |
| **Zonas inundadas** en vez de puntos, y zonas que no se inundan | Etiquetas más fieles | Equipo con barrios, municipio y gestión de riesgos | Por hacer |
| **Separar desborde de río y anegamiento por lluvia** | Son procesos distintos; noticias de 2023 y 2024 describen desbordes del Teaone en barrios del sur y obstrucciones de drenaje [9] | Equipo | Por hacer |
| **Red de drenaje y alcantarillado** | Probable explicación del anegamiento urbano | Pedir al municipio | No encontrada en línea |
| **Registros posteriores a julio de 2023** | Sobre todo útiles como **prueba independiente** | Pedir a la SGR | No se halló un registro descargable; solo informes en PDF [10] |
| Tesis doctoral sobre inundaciones en la cuenca baja de los ríos Esmeraldas y Teaone [7] | Posibles zonas y causas | Descargar a mano | El repositorio rechazó el acceso automático; no se leyó |

La precipitación del INAMHI sigue aportando poco dentro de la ciudad ([fuentes de datos](fuentes-de-datos.md), sección 6).

## 5. Cómo evaluar sin engañarse

1. Escribir **antes** qué variables y datos se añadirán.
2. Reservar los eventos nuevos (posteriores a julio de 2023) como prueba que no se toca hasta el final.
3. Mantener bloques espaciales y reportar el intervalo de incertidumbre.
4. Informar todos los intentos, también los que empeoren.

## 6. Propuesta para la meta

Presentar esta evidencia a quien dirige el proyecto y decidir una de dos:

- **Mantener** la meta de la ERS y declarar que no se cumple.
- **Revisarla** formalmente (cambio de la ERS) a algo verificable, por ejemplo: AUC-ROC en bloques espaciales por encima de un mínimo acordado y Brier claramente menor que el de referencia. La cifra la deben fijar el equipo y el docente antes de probar las mejoras.

## 7. Análisis declarado: HAND

### Declaración previa

Escrita el 28 de noviembre de 2026, **antes de calcular la variable y de entrenar con ella**.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | Añadir HAND (altura sobre el drenaje más cercano) aumenta el AUC-ROC en bloques espaciales |
| Terreno | El mismo DEM, ventana de hasta 10 km, resolución de análisis de 30 m y relleno de depresiones que TWI y SPI |
| Drenaje | Celdas con área aportante de **0,5 km² o más** (acumulación de flujo múltiple ya usada). Las salidas en el borde de la ventana cuentan como drenaje |
| HAND | Altura de la celda menos la altura de la celda de drenaje a la que llega siguiendo la bajada más pronunciada sobre el terreno rellenado; nunca menor que cero. Interpolación bilineal a 12,5 m |
| Modelo | Mismos registros, agua excluida, particiones, franja, sorteos, semilla, hiperparámetros y VIF 5 que el modelo 2. Solo se añade HAND; si el VIF la excluye, ese es el resultado |
| Medida principal | Diferencia de AUC-ROC agrupado frente a las 10 variables actuales, emparejada sorteo a sorteo |
| Criterio de mejora | Diferencia media **mayor de 0,03** y positiva en **al menos 8 de 10** sorteos. El umbral es una convención fijada de antemano |
| Medidas secundarias | Brier y AUC por partición |
| Límites | Una sola ejecución, sin probar otros umbrales. Los registros son los mismos ya evaluados: **no es una prueba independiente**. La meta de la ERS no cambia y el modelo 2 sigue siendo el principal |

### Resultado

Ejecutado una vez el 28 de noviembre de 2026, después de la declaración. **El criterio de mejora no se cumple: añadir HAND no aumentó el AUC-ROC.**

| Medida (media de 10 sorteos) | Sin HAND | Con HAND |
|---|---:|---:|
| AUC-ROC agrupado | 0,652 | 0,645 |
| Rango del AUC-ROC entre sorteos | 0,543 a 0,743 | 0,541 a 0,723 |
| Brier (referencia sin información: 0,25) | 0,256 | 0,253 |
| AUC-ROC, partición 1 | 0,767 | 0,761 |
| AUC-ROC, partición 2 | 0,577 | 0,525 |
| AUC-ROC, partición 3 | 0,608 | 0,561 |
| AUC-ROC, partición 4 | 0,712 | 0,719 |
| AUC-ROC, partición 5 | 0,621 | 0,691 |

| Criterio | Exigido | Obtenido |
|---|---:|---:|
| Diferencia media de AUC-ROC | más de +0,03 | **−0,007** |
| Sorteos con diferencia positiva | al menos 8 de 10 | **4 de 10** |

Diferencia sorteo a sorteo: +0,023, −0,023, +0,025, +0,021, −0,039, +0,001, −0,020, −0,017, −0,002 y −0,038.

**Cómo leerlo**

- HAND entró en el modelo (VIF 2,3), pero con ella la **elevación** superó el límite de VIF (6,2) y quedó excluida, también en 4 de las 5 particiones. La comparación equivale, en buena parte, a **cambiar elevación por HAND**; en ambos casos se usan 9 variables y NDBI queda fuera.
- El Brier bajó 0,002 y sigue peor que la referencia.
- La ejecución sin HAND reprodujo las cifras del modelo 2, y ambas usaron las mismas celdas, particiones y sorteos.
- El resultado vale para esta definición, este DEM y estos registros. No demuestra que HAND sea inútil con un terreno o unos registros mejores.
- No se probaron otros umbrales ni combinaciones. No se creó ni se cambió ningún modelo del sistema.

**Revisión de la variable** (posterior, sin registros ni entrenamiento): en tierra, la red de drenaje sigue los valles. De las celdas de drenaje de la ventana, una parte grande está sobre el mar, que el DEM representa como una superficie plana de unos 13 a 14 m; las laderas que bajan a la costa miden su altura sobre esa superficie. En el área evaluada, la mediana de HAND es 4,3 m y el máximo 163 m.

Código: [cálculo de HAND](../backend/app/geo/hand.py), [sus pruebas](../backend/tests/test_hand.py) y [el guion del análisis](../scripts/analisis/hand.py). No forma parte del cálculo habitual de variables.

## 8. Análisis declarado: terreno FABDEM

### Declaración previa

Escrita el 28 de noviembre de 2026, **antes de descargar el terreno, calcular variables y entrenar con él**. Es el **segundo intento** de mejora sobre los mismos registros.

**Motivo.** El DEM actual es SRTM de 30 m remuestreado a 12,5 m y modificado para corregir imágenes de radar; ASF indica que no sustituye a un modelo de elevación convencional [11]. El terreno oficial del MAG requiere usuario y el sitio de SigTierras no respondió. FABDEM V1-2 [12][13] es un modelo de 30 m derivado de Copernicus GLO-30 al que se le quitaron edificios y árboles, de descarga directa y licencia CC BY-NC-SA 4.0.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | Usar FABDEM en lugar del DEM actual aumenta el AUC-ROC en bloques espaciales |
| Qué cambia | Solo el archivo de elevación de **elevación, pendiente, TWI y SPI**. Las otras seis variables son las mismas |
| Cálculo | El mismo código y parámetros: ventana de hasta 10 km, 30 m, relleno de depresiones, flujo múltiple, Horn, interpolación bilineal a 12,5 m |
| Datos del terreno | Teselas V1-2 que cubran la ventana, unidas sin editar valores. Donde falte dato, queda sin dato |
| Celdas | Las dos ejecuciones usan las mismas celdas: las válidas con ambos terrenos |
| Modelo | Mismos registros, agua excluida, particiones, franja, sorteos, semilla, hiperparámetros y VIF 5 que el modelo 2. No se añade HAND |
| Medida principal | Diferencia de AUC-ROC agrupado frente al DEM actual, emparejada sorteo a sorteo |
| Criterio de mejora | El de la sección 7: diferencia media **mayor de 0,03** y positiva en **al menos 8 de 10** sorteos |
| Medidas secundarias | Brier, AUC por partición y variables excluidas por VIF |
| Límites | Una sola ejecución. Probar varias veces sobre los mismos registros aumenta la probabilidad de una mejora por azar: aunque se cumpla, sería un indicio y no una prueba independiente. No cambia la meta de la ERS ni el modelo principal |

### Resultado

Ejecutado una vez el 28 de noviembre de 2026, después de la declaración. **El criterio de mejora no se cumple: con FABDEM el AUC-ROC fue algo menor.**

| Medida (media de 10 sorteos) | DEM actual | FABDEM |
|---|---:|---:|
| AUC-ROC agrupado | 0,652 | 0,633 |
| Rango del AUC-ROC entre sorteos | 0,543 a 0,743 | 0,529 a 0,742 |
| Brier (referencia sin información: 0,25) | 0,256 | 0,263 |
| AUC-ROC, partición 1 | 0,767 | 0,714 |
| AUC-ROC, partición 2 | 0,577 | 0,575 |
| AUC-ROC, partición 3 | 0,608 | 0,591 |
| AUC-ROC, partición 4 | 0,712 | 0,732 |
| AUC-ROC, partición 5 | 0,621 | 0,601 |

| Criterio | Exigido | Obtenido |
|---|---:|---:|
| Diferencia media de AUC-ROC | más de +0,03 | **−0,019** |
| Sorteos con diferencia positiva | al menos 8 de 10 | **1 de 10** (por 0,0004) |

Diferencia sorteo a sorteo: −0,021, −0,044, −0,009, −0,019, −0,042, −0,013, −0,001, +0,000, −0,014 y −0,028.

**Comprobaciones**

- Con el DEM actual, el guion reprodujo exactamente las cuatro variables guardadas y las cifras del modelo 2.
- Las dos ejecuciones usaron las mismas 167 589 celdas, particiones y sorteos. En ambas el VIF excluyó solo NDBI.
- El terreno sí cambió las variables: la correlación entre la versión actual y la de FABDEM es 0,995 en elevación, 0,93 en pendiente, 0,65 en TWI y 0,04 en SPI.
- El cálculo promedia las celdas, en lugar de interpolarlas, cuando el DEM viene en grados (como FABDEM), porque compara su tamaño de celda sin convertir unidades. Se mantuvo el código declarado; es un defecto pendiente de corregir y no se midió su efecto.

**Lectura.** Un terreno sin edificios ni árboles no mejoró el modelo con estos registros. No demuestra que ambos terrenos sean equivalentes ni dice qué pasaría con el terreno oficial de mayor resolución.

Código: [descarga de las teselas](../scripts/datos/descargar_fabdem.py) y [guion del análisis](../scripts/analisis/fabdem.py). Después de la ejecución solo se cambió el formato del guion.


## 9. Análisis declarado: eventos de 2026 como prueba independiente

### Declaración previa

Escrita el 7 de diciembre de 2026, **antes de ubicar los barrios en el mapa y de calcular ninguna medida con ellos**. Es el **tercer intento** de mejora, pero el primero que usa información que el modelo no vio.

**Motivo.** Los dos intentos anteriores cambiaron variables sobre los mismos registros y no mejoraron. Las inundaciones de septiembre a diciembre de 2026 en Esmeraldas (prensa local y reportes públicos de la SGR) ocurrieron después de los registros de entrenamiento y sirven de prueba independiente.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | El modelo vigente (00919635) asigna a los barrios inundados en 2026 una probabilidad mayor que a las demás celdas de la ciudad |
| Fuente de las etiquetas | Barrios que la prensa o la SGR nombran como inundados entre septiembre y diciembre de 2026. Cada barrio debe tener al menos una fuente citada |
| Ubicación | Punto o polígono del barrio en OpenStreetMap. Un barrio sin ubicación clara en OpenStreetMap **se descarta**; no se busca otra fuente para ubicarlo |
| Unidad de análisis | Una celda de 12,5 m por barrio: la de mayor probabilidad en un radio de 250 m del punto (el área de un barrio es mayor que un punto y su posición es aproximada). Si OpenStreetMap trae polígono, se usa dentro del polígono |
| Independencia | Se **excluye** todo barrio con una celda positiva de entrenamiento a menos de 250 m (la misma franja del modelo). Su acierto no sería prueba |
| Referencia | Celdas válidas del modelo a más de 200 m de cualquier celda positiva de entrenamiento y de cualquier barrio del análisis. Para ser comparable con la unidad de análisis, a cada una se le asigna el máximo en un radio de 250 m |
| Medida principal | AUC-ROC de los barrios independientes frente a la referencia, con intervalo de confianza del 95 % por bootstrap (2 000 remuestreos, semilla 42) |
| Medida secundaria | Percentil de cada barrio y proporción en las clases alta y muy alta |
| Criterio | Se considera que el modelo **generaliza** si hay al menos 8 barrios independientes, el AUC es mayor de 0,70 y el límite inferior del intervalo es mayor de 0,5. Con menos de 8 barrios solo se informan los percentiles, sin AUC |
| Reentrenamiento | Solo se prueba si hay **al menos 15 barrios independientes**. Con menos, la prueba sería ruido. Si se hace: los barrios entran como positivos con peso igual al de un registro, los bloques de 1 km que los contienen no entran en el entrenamiento de su partición y la evaluación se hace solo en bloques que no entrenaron |
| Límites | (1) Los barrios son zonas, no áreas inundadas medidas: el punto tiene incertidumbre de cientos de metros. (2) La referencia supone que el resto de la ciudad no se inundó, lo que no está confirmado: sesga el AUC a la baja. (3) La prensa nombra barrios más afectados o más visibles. (4) No se eligen ni se quitan barrios después de ver el resultado. No cambia la meta de la ERS ni el modelo vigente |

Se informará el resultado completo aunque no cumpla el criterio ni suba ninguna métrica.


### Resultado

Ejecutado una vez el 7 de diciembre de 2026, después de la declaración. **Con 6 barrios independientes no se alcanza el mínimo de 8 fijado para calcular el AUC, ni el de 15 para reentrenar. No se hizo ninguna de las dos cosas.**

De 10 nombres de la prensa, 9 se ubicaron como punto en OpenStreetMap; Isla Propicia es una isla sin punto de barrio y se descartó. Los otros nombres (Simón Plata Torres, Los Mangos, La Tormenta, Unidos Somos Más, Bellavista Norte, La Fontana, El Embudo, 24 de Mayo) no aparecen en OpenStreetMap con esa ubicación y también se descartaron, según la regla declarada. Tres barrios tienen una celda positiva de entrenamiento a menos de 250 m (Las 50 Casas, Gatazo y Codesa) y se excluyeron.

| Barrio independiente | Positiva más cercana | Probabilidad máxima en 250 m | Percentil frente a la referencia |
|---|---:|---:|---:|
| Ciudadela La Nueva Concordia | 353 m | 0,927 | 86,4 |
| Sihabitad | 471 m | 0,913 | 81,6 |
| Ciudadela La Victoria | 345 m | 0,901 | 77,6 |
| La Tolita 1 | 664 m | 0,893 | 73,2 |
| La Primavera | 364 m | 0,877 | 66,2 |
| 31 de Mayo | 842 m | 0,844 | 59,2 |

La mediana de los percentiles es **75,4**: los seis barrios quedan por encima de la mitad de la referencia (20 000 celdas válidas, a más de 200 m de cualquier positiva y barrio, mediana 0,782 con el mismo máximo en 250 m). En el punto del barrio, la clase es 3 en tres de ellos, 4 en dos y 5 en uno.

**Lectura.** Es coherente con que el modelo tiene capacidad moderada de generalizar, pero **no demuestra nada**: seis barrios, ubicados por un punto, no bastan para un AUC ni un intervalo. Todos superan la mediana, lo que sería raro por azar (probabilidad 1/64 si fueran independientes y no hubiera señal), pero la referencia supone que el resto de la ciudad no se inundó, y los barrios más urbanizados y bajos tienden a tener probabilidad alta por el relieve, no necesariamente por haberse inundado. Las medidas del modelo no cambian (AUC 0,772; Brier 0,200).

**Qué haría falta.** Al menos 15 barrios independientes, o mejor, las áreas inundadas del GAD, Bomberos o la SNGRE. Con el número actual, reentrenar sería sobreajustar al ruido.

Código: [guion del análisis](../scripts/analisis/eventos_2026.py).

## 10. Análisis declarado: inundación detectada con Sentinel-1

### Declaración previa

Escrita el 7 de diciembre de 2026, **antes de descargar las imágenes y de calcular nada con ellas**. Es el **cuarto intento**. Motivo: los barrios de la prensa son pocos y sin geometría (sección 9), y el mapa de Copernicus EMS para Esmeraldas (EMSR870, marzo de 2026) nunca se entregó por limitaciones de teledetección. Se obtiene un mapa propio de agua visible por radar.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | El modelo vigente da mayor probabilidad a las celdas donde el radar detecta inundación en diciembre de 2026 que a las demás |
| Imágenes | Sentinel-1 RTC (gamma0, VV, 10 m) de Microsoft Planetary Computer, órbita descendente 40. **Durante**: 5 de diciembre de 2026, 10:59 UTC. **Antes**: 17 y 23 de noviembre de 2026 (mediana de ambas). Sin cuenta ni credenciales propias |
| Zona | La del modelo vigente (área PUGS) |
| Celda inundada | VV de diciembre menor de −18 dB **y** descenso de al menos 3 dB frente a la mediana de «antes» **y** VV de «antes» mayor de −18 dB (excluye agua permanente) **y** pendiente menor de 5° (excluye sombra de radar en laderas). Manchas de menos de 5 celdas de 10 m se descartan. Los umbrales son los habituales en la literatura y **no se ajustan** tras ver el resultado |
| Unidad | Celdas del modelo (12,5 m) con al menos 50 % de su área detectada como inundada |
| Independencia | Se excluyen celdas a menos de 250 m de una positiva de entrenamiento |
| Referencia | Celdas válidas a más de 200 m de cualquier positiva de entrenamiento y de cualquier celda detectada |
| Medida principal | AUC-ROC de las celdas detectadas frente a la referencia, con intervalo del 95 % por bootstrap **por bloques de 1 km** (2 000 remuestreos, semilla 42) |
| Criterio de generalización | AUC mayor de 0,70, límite inferior mayor de 0,5, y al menos 200 celdas detectadas en al menos 5 bloques de 1 km |
| Reentrenamiento | Solo si se cumple el criterio anterior. Las celdas detectadas, submuestreadas a un máximo de 3 veces los positivos actuales, entran como positivas; los negativos y el protocolo son los del modelo 3 (bloques de 1 km, 5 particiones, franja de 250 m, 10 sorteos). Se evalúa el AUC solo en celdas de bloques que no entrenaron. Mejora si la diferencia media frente a 0,772 es mayor de 0,03 en al menos 8 de 10 sorteos. Una sola ejecución |
| Límites | (1) El radar no ve bien el agua entre edificios: en zona urbana densa **subestima** la inundación y detecta sobre todo agua abierta junto a ríos y terrenos bajos. (2) Una sola imagen, a las 6 de la mañana del 5 de diciembre: puede estar antes o después del pico. (3) Lluvia fuerte y viento alteran el retorno. (4) Es agua detectada, no inundación confirmada en campo. (5) Etiquetas con ruido distinto al de los registros de entrenamiento, así que una mejora no sería comparable de forma estricta. No cambia la meta ni el modelo vigente |

Se informará el resultado completo aunque no cumpla el criterio.

### Resultado

Ejecutado una vez el 7 de diciembre de 2026, después de la declaración y sin cambiar ningún umbral. **El criterio de generalización no se cumple: el radar detecta casi nada en la zona del modelo y no hay base para calcular un AUC ni para reentrenar.**

| Medida | Resultado |
|---|---:|
| Píxeles de 10 m detectados como inundados en la ventana | 4 829 (0,33 %) |
| Celdas del modelo detectadas (≥ 50 % del área, pendiente < 5°) | **13** de 245 644 |
| Celdas detectadas independientes de los registros de entrenamiento | **4**, en **1** bloque de 1 km |
| Mínimo exigido | 200 celdas en 5 bloques |
| Probabilidad media del modelo en esas 4 celdas / en la referencia | 0,82 / 0,34 |
| AUC con esas 4 celdas | 0,956 (IC 0,92 a 0,98, de un solo bloque) |

**Lectura.** Las cuatro celdas independientes tienen probabilidad alta, pero con 4 celdas de un solo bloque el AUC de 0,956 **no tiene valor**: es ruido y el intervalo es engañoso porque no hay variación entre bloques. No lo cito como mejora ni como evidencia de generalización.

La causa es la prevista en los límites: el radar no detecta bien el agua entre edificios, y la inundación de Esmeraldas fue sobre todo urbana. Además, una sola imagen a las 6 de la mañana del 5 de diciembre puede haber quedado fuera del pico. El camino no sirve para esta ciudad con una sola imagen.

Las medidas del modelo no cambian (AUC 0,772; Brier 0,200).

Código: [descarga](../scripts/datos/descargar_sentinel1.py) y [guion del análisis](../scripts/analisis/sentinel1.py). Las imágenes quedan en `datos/` (no se suben al repositorio).

## 11. Análisis declarado: otros algoritmos con los mismos datos

### Declaración previa

Escrita el 7 de diciembre de 2026, **antes de escribir el guion y de entrenar ninguna variante**. Es el **quinto intento**. Las variables (secciones 7 y 8), los registros (sección 2), los barrios (sección 9) y el radar (sección 10) no mejoraron el modelo. Falta probar el **algoritmo**: con 77 celdas positivas, un modelo más simple o más regularizado puede generalizar mejor que LightGBM con sus hiperparámetros actuales, que no se ajustaron nunca.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | Un algoritmo más regularizado aumenta el AUC-ROC en bloques espaciales frente al LightGBM vigente |
| Qué cambia | **Solo** el algoritmo de cada partición. Los mismos datos, celdas válidas, registros, 10 variables, VIF 5, bloques de 1 km, 5 particiones, franja de 250 m, negativos a más de 200 m 1:1, 10 sorteos y semilla 42 del modelo 3 |
| Referencia | LightGBM vigente. Antes de comparar, el guion debe **reproducir exactamente** AUC 0,7723 y Brier 0,2003; si no, se detiene |
| Variante B | LightGBM con más regularización: 4 hojas, profundidad 2, mínimo 20 datos por hoja, lambda_l2 10, 200 rondas y tasa 0,03 |
| Variante C | Regresión logística con penalización L2 (coeficiente de regularización 1) sobre variables estandarizadas con la media y desviación del entrenamiento de cada partición |
| Variante D | Bosque aleatorio (modo rf de LightGBM): 200 árboles, 7 hojas, mínimo 10 datos por hoja, 63,2 % de los datos y 50 % de las variables por árbol |
| Medida principal | Diferencia de AUC-ROC agrupado de cada variante frente a la referencia, emparejada sorteo a sorteo |
| Criterio de mejora | El de las secciones 7 y 8: diferencia media **mayor de 0,03** y positiva en **al menos 8 de 10** sorteos |
| Medidas secundarias | Brier y AUC por partición |
| Multiplicidad | Son tres variantes sobre los mismos registros: aunque una cumpla, sería un **indicio** y no una prueba. Solo se tomaría como candidata para una prueba independiente (los barrios de la sección 9), nunca para sustituir el modelo |
| Brier | Con negativos 1:1 el Brier sin información es 0,25; llegar a 0,10 exige un AUC cercano a 0,95. Cambiar de algoritmo no cambia esa relación |
| Límites | Una sola ejecución por variante, sin ajustar hiperparámetros tras verlas. No cambia la meta de la ERS ni el modelo vigente |

Se informará el resultado completo aunque ninguna variante cumpla.

### Resultado

Ejecutado una vez el 7 de diciembre de 2026, después de la declaración. La referencia reprodujo exactamente el modelo vigente (AUC 0,7723; Brier 0,2003; 77 celdas positivas). **Ninguna variante cumple el criterio de mejora.**

| Algoritmo | AUC-ROC (media de 10 sorteos) | Rango | Brier | Diferencia media | Sorteos con mejora |
|---|---:|---|---:|---:|---:|
| A. LightGBM vigente | 0,772 | 0,719 a 0,823 | 0,200 | | |
| B. LightGBM regularizado | 0,788 | 0,746 a 0,843 | 0,185 | +0,016 | 10 de 10 |
| C. Regresión logística L2 | 0,710 | 0,657 a 0,806 | 0,220 | −0,062 | 0 de 10 |
| D. Bosque aleatorio | 0,782 | 0,735 a 0,822 | 0,193 | +0,010 | 7 de 10 |

AUC por partición (1 a 5): A 0,742 · 0,679 · 0,826 · 0,844 · 0,804; B 0,779 · 0,662 · 0,848 · 0,861 · 0,834; D 0,748 · 0,641 · 0,858 · 0,860 · 0,848.

**Lectura.** Un modelo más regularizado (B) mejora en los 10 sorteos, pero por solo 0,016, la mitad del umbral fijado (0,03): es consistente, pequeño y no basta. El modelo lineal es claramente peor, así que la relación con las variables no es lineal. La mejora de B y D es de la misma magnitud que la variación entre particiones (0,68 a 0,86), por lo que no se puede separar del azar de la muestra. El Brier baja a 0,185, muy lejos de 0,10. **La meta de 0,92 no está cerca con ningún algoritmo.** Con 77 celdas positivas y estas variables, el techo parece estar alrededor de 0,78 a 0,80.

Código: [guion del análisis](../scripts/analisis/algoritmos.py).

## 12. Perfil regularizado y Brier a la prevalencia de la población

Decidido el 7 de diciembre de 2026, **después** de la sección 11. No es un análisis de hipótesis: es una decisión de operación y una métrica adicional, descritas aquí para que no se confundan con una mejora probada.

### Perfil de hiperparámetros

Los modelos nuevos se entrenan con el perfil **regularizado** de la sección 11 (4 hojas, profundidad 2, mínimo 20 datos por hoja, lambda_l2 10). Razones y límites:

- En la comparación declarada superó al perfil anterior en los 10 sorteos (AUC 0,788 frente a 0,772; Brier 0,185 frente a 0,200), pero por **+0,016**, la mitad del umbral fijado de antemano. **No es una mejora demostrada.** Se adopta porque no empeora, usa árboles más pequeños con pocas celdas positivas y no cuesta nada.
- Los modelos anteriores siguen siendo los de la base de datos y no cambian. Cada modelo nuevo guarda en su resumen el perfil y los valores con que se entrenó, y el registro de experimentos muestra la columna `perfil`.
- El perfil anterior sigue disponible en el código (`standard`) para reproducir los análisis de las secciones 7 a 11, que lo fijan de forma explícita.
- No cambia la meta ni la regla de aceptación.

### Brier a la prevalencia de la población (métrica adicional)

**Qué es.** La muestra de entrenamiento y validación tiene una celda no inundada por cada inundada, y el Brier de 0,200 está en esa escala. Esta métrica corrige las probabilidades al cambio de prevalencia (sumando log(π/(1−π)) − log(s/(1−s)) al logit) y hace que cada celda no inundada pese lo que representa de las celdas candidatas. La prevalencia π es la de **celdas con registro** (77 de unas 203 000 celdas candidatas), es decir, un **límite inferior**: la prevalencia real de inundación es desconocida porque no todo se registra.

**Resultado** (mismos datos, particiones y sorteos del modelo 3; descriptivo, una ejecución):

| Perfil | AUC | Brier de la muestra (sin información: 0,25) | Brier de la población | Referencia sin información | Habilidad |
|---|---:|---:|---:|---:|---:|
| Estándar | 0,772 | 0,200 | 0,000400 | 0,000378 | −0,004 |
| Regularizado | 0,788 | 0,185 | 0,000400 | 0,000378 | +0,001 |

**Lectura.** A esa prevalencia el Brier es de unas cuatro diezmilésimas, **muy por debajo de 0,10**, pero **no se debe leer como que el modelo cumple**: quien predice siempre la prevalencia obtiene 0,000378. La habilidad (1 − Brier/referencia) es cercana a 0: a la escala de la población, el modelo no es mejor que no saber nada. Las falsas alarmas sobre cientos de miles de celdas no inundadas pesan tanto como los aciertos sobre 77 positivas. El AUC de 0,77 indica que ordena razonablemente las celdas, pero sus probabilidades no sirven como frecuencias absolutas, como ya advierte el aviso de «probabilidad relativa».

**Cómo se reporta.** Como métrica adicional en el detalle del modelo y en el registro de experimentos (`brier_poblacion`, `habilidad_brier`), siempre junto a su referencia. **No decide la aceptación**, que sigue siendo AUC ≥ 0,92 y Brier ≤ 0,10 de la muestra. Usarla para declarar que se cumple el Brier de la ERS sería engañoso: el 0,10 solo es exigente para la muestra 1:1.

Código: [`brier_poblacion.py`](../scripts/analisis/brier_poblacion.py) y `population_brier` en [`modeling.py`](../backend/app/geo/modeling.py).

## 13. Análisis declarado: las herramientas que menciona el artículo

### Declaración previa

Escrita el 9 de diciembre de 2026, **antes de calcular las variables nuevas, de escribir el guion y de entrenar**. Es el **sexto intento** sobre los mismos registros. El artículo del equipo describe cinco algoritmos, búsqueda de hiperparámetros y variables que el sistema no usaba. Las cifras del artículo (AUC-ROC 0,946; 1 480 puntos; levantamientos con GNSS) **no proceden de los datos de este proyecto** y no son una referencia ni una meta de este análisis.

| Elemento | Definición fijada |
|---|---|
| Hipótesis | Alguna combinación de algoritmo y variables del artículo supera en AUC-ROC al modelo 3 |
| Algoritmos | Random Forest (modo `rf` de LightGBM), XGBoost, LightGBM, SVM con núcleo de base radial y red neuronal (MLP) de tres capas ocultas con abandono 0,2 y activación ReLU |
| Implementación | SVM y MLP se escriben con NumPy y SciPy: la política de control de aplicaciones de este equipo bloquea scikit-learn y no se elude |
| Hiperparámetros | Búsqueda anidada: dentro de cada entrenamiento, 12 combinaciones fijadas de antemano en el guion se comparan por AUC en las particiones interiores y gana la mejor. La partición evaluada no interviene. Sustituye a la optimización bayesiana del artículo |
| Variables, conjunto A | Las 10 del modelo 3 |
| Variables, conjunto B | Las 10 más orientación (seno y coseno), curvatura plana, curvatura de perfil, distancia a la costa (OpenStreetMap) y NDWI (la misma escena Sentinel-2). VIF 5 como siempre |
| Precipitación | **No se incluye.** No hay estaciones disponibles y CHIRPS tiene celdas de unos 5 km: en una ciudad de unos 10 km solo indicaría la posición |
| Protocolo | El del modelo 3: bloques de 1 km, 5 particiones, franja de 250 m, negativos a más de 200 m 1:1, 10 sorteos, semilla 42, mismas celdas válidas. SVM y MLP usan variables estandarizadas con la media y desviación del entrenamiento |
| Referencia | LightGBM del modelo 3 sin búsqueda. El guion debe reproducir AUC 0,7723 y Brier 0,2003 antes de comparar |
| Medida principal | Diferencia de AUC-ROC agrupado de cada combinación frente a la referencia, emparejada sorteo a sorteo |
| Criterio de mejora | Diferencia media mayor de **0,03** y positiva en **al menos 8 de 10** sorteos |
| Medidas secundarias | Brier, AUC-PR, F1 e índice Kappa (corte 0,5), como en el artículo |
| Multiplicidad | Son **10 combinaciones**. Aunque una cumpla, sería un indicio y no una prueba: no sustituye al modelo ni cambia la meta |

Se informará el resultado completo de las diez, cumpla alguna o ninguna.

### Resultado

Ejecutado una vez el 9 de diciembre de 2026, después de la declaración. La referencia reprodujo el modelo 3 (AUC 0,7723; Brier 0,2003). **Ninguna de las diez combinaciones cumple el criterio de mejora.**

| Variables | Algoritmo | AUC-ROC | Brier | AUC-PR | F1 | Kappa | Diferencia de AUC | Sorteos con mejora |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Modelo 3 | LightGBM sin búsqueda | 0,772 | 0,200 | 0,746 | 0,693 | 0,391 | | |
| A (10) | XGBoost | 0,777 | 0,192 | 0,749 | 0,715 | 0,432 | +0,005 | 8 de 10 |
| A (10) | LightGBM | 0,776 | 0,194 | 0,746 | 0,699 | 0,405 | +0,004 | 5 de 10 |
| A (10) | Random Forest | 0,771 | 0,195 | 0,733 | 0,711 | 0,412 | −0,002 | 5 de 10 |
| A (10) | SVM-RBF | 0,714 | 0,215 | 0,686 | 0,671 | 0,344 | −0,058 | 2 de 10 |
| A (10) | MLP | 0,705 | 0,244 | 0,672 | 0,662 | 0,319 | −0,068 | 0 de 10 |
| B (con las del artículo) | LightGBM | 0,770 | 0,195 | 0,744 | 0,711 | 0,419 | −0,002 | 5 de 10 |
| B | XGBoost | 0,763 | 0,198 | 0,732 | 0,706 | 0,414 | −0,009 | 3 de 10 |
| B | Random Forest | 0,755 | 0,199 | 0,717 | 0,708 | 0,406 | −0,018 | 2 de 10 |
| B | SVM-RBF | 0,694 | 0,223 | 0,663 | 0,630 | 0,287 | −0,078 | 0 de 10 |
| B | MLP | 0,685 | 0,264 | 0,662 | 0,641 | 0,291 | −0,087 | 0 de 10 |

**Lectura.**

- Los tres algoritmos de árboles quedan juntos (0,77 a 0,78); SVM y la red neuronal son claramente peores con tan pocos ejemplos.
- Añadir orientación, curvaturas, distancia a la costa y NDWI **no mejoró ningún algoritmo**: las cinco combinaciones B quedan por debajo de su par A. En B, el VIF excluyó NDVI y NDBI en todas las particiones, por su relación con NDWI.
- La búsqueda de hiperparámetros apenas cambió el resultado.
- Con estos datos, ninguna herramienta del artículo se acerca a las cifras que este reporta (AUC 0,946; Brier 0,084). El límite está en los datos, no en el algoritmo.

**Diferencias con el artículo:** búsqueda de 12 combinaciones en lugar de optimización bayesiana; SVM y MLP propios (NumPy); Random Forest con LightGBM; sin precipitación; las particiones interiores de la búsqueda no aplican la franja de separación; no se hizo la prueba de Wilcoxon (se mantiene el criterio declarado).

Código: [variables](../scripts/analisis/variables_articulo.py) y [comparación](../scripts/analisis/herramientas_articulo.py).

## 14. Análisis declarado: entrenar con la provincia y evaluar en la ciudad

Escrito el 9 de diciembre de 2026, **antes de descargar el relieve y las capas de la provincia y de entrenar nada**. Es el **séptimo intento**. El registro de la SGR que usa el sistema tiene 634 eventos de inundación en la provincia, frente a 123 en el rectángulo de la ciudad. La pregunta es si esos ejemplos de fuera ayudan a predecir **dentro de la ciudad**.

**No se evalúa en la provincia.** A esa escala, separar valles de montañas es fácil y el AUC subiría sin que el mapa urbano mejore.

| Elemento | Fijado |
|---|---|
| Prueba | La del modelo 3: mismas celdas positivas y negativas de la ciudad, particiones, franja, sorteos y semilla |
| Variables (8) | Elevación, pendiente, TWI, SPI, distancia y densidad de cauces y de vías. Sin NDVI ni NDBI: no hay una imagen sin nubes de toda la provincia |
| Terreno | Copernicus GLO-30, con el mismo cálculo hidrológico (30 m y 10 km de margen), por teselas |
| Vías y cauces | OpenStreetMap de toda la zona; mismo radio de densidad |
| Variables de la ciudad | Recalculadas igual que las de la provincia, en el centro de las mismas celdas |
| Positivas de fuera | Registros de la provincia fuera del rectángulo de la ciudad, uno por celda de 12,5 m |
| Negativas de fuera | Por cada positiva, un punto de una vía a entre 200 m y 2 km de ella y a más de 200 m de cualquier registro, distinto en cada sorteo |
| Franja | Los puntos de fuera también respetan la franja de 250 m de la partición evaluada |
| Algoritmo | LightGBM con los hiperparámetros del modelo 3 |

**Ejecuciones.** R0: modelo 3 (10 variables). R1: solo ciudad, 8 variables nuevas. **R2: ciudad y provincia, 8 variables (la decisiva).** R3: solo provincia, probada en la ciudad (descriptiva).

**Criterio.** Hay mejora si **R2 menos R0** da una diferencia media de AUC **mayor de 0,03** y positiva en **al menos 8 de 10** sorteos. R2 menos R1 mide el efecto de los datos por sí solo y se informa aparte. Pase lo que pase, no se cambia el modelo en producción sin decidirlo antes.

### Corrección decidida después de ver el primer resultado

La primera ejecución dio **R2 = 0,536** y **R3 = 0,474** (peor que al azar). La causa es un **defecto del diseño anterior**: las negativas de fuera se tomaron sobre las vías, así que su distancia a vías era casi cero (mediana 3 m, frente a 46 m en las positivas), al revés que en la ciudad (26 m en las negativas y 10 m en las positivas).

**Cambio (único):** cada negativa de fuera es un punto al azar a entre 200 m y 2 km de su positiva, fuera del agua, **con una distancia a la vía más cercana parecida a la de esa positiva** (±25 %, mínimo ±10 m). Se llaman R2c y R3c. Criterio sin cambios: R2c menos R0. Al decidirse tras ver datos, una mejora aquí tendría que confirmarse con datos nuevos.

### Resultado

**Ninguna versión cumple el criterio: entrenar con la provincia empeora el modelo en la ciudad.** Se usaron 346 celdas positivas de fuera de la ciudad (327 en R2 y R3, que descartan las que no tienen una vía cercana).

| Ejecución | AUC en la ciudad | Brier | Diferencia con R0 | Sorteos a favor |
|---|---:|---:|---:|---:|
| R0, modelo 3 (10 variables) | 0,772 | 0,200 | | |
| R1, solo ciudad (8 variables, GLO-30) | 0,763 | 0,202 | −0,009 | 4 de 10 |
| R2, ciudad y provincia (diseño declarado, defectuoso) | 0,536 | 0,327 | −0,236 | 0 de 10 |
| R3, solo provincia (defectuoso) | 0,474 | 0,508 | −0,298 | 0 de 10 |
| **R2c, ciudad y provincia, negativas corregidas** | **0,691** | 0,225 | **−0,082** | 0 de 10 |
| R3c, solo provincia, negativas corregidas | 0,595 | 0,257 | | |

**Lectura.**

- El cambio de relieve y la falta de NDVI y NDBI casi no pesan (R1 frente a R0): la caída viene de los datos de fuera.
- Con las negativas corregidas, un modelo que solo vio la provincia llega a 0,60 en la ciudad. Los patrones de fuera sirven poco dentro; la explicación probable es que son inundaciones de otro tipo (ríos en zona rural), aunque no se ha comprobado.
- Al juntar los datos, los de fuera superan en número a los de la ciudad (unos cinco a uno) y arrastran el modelo.
- No se probó dar menos peso a los datos de fuera: sería otro intento sobre las mismas celdas de prueba.

Código: [prueba con la provincia](../scripts/analisis/provincia.py).

## 15. Análisis declarado: distancia y altura sobre los ríos principales

Escrito el 9 de diciembre de 2026, **antes de calcular las variables**. Es el **octavo intento** sobre las mismas celdas de prueba, así que una mejora pequeña podría deberse al azar.

**Motivo.** Las inundaciones grandes de la ciudad son desbordes de los ríos Teaone y Esmeraldas. La distancia a cauces del modelo 3 trata igual a un río y a una zanja, y la elevación es sobre el nivel del mar, no sobre el río vecino. La sección 7 probó HAND, que mide la altura sobre **cualquier** drenaje.

| Elemento | Fijado |
|---|---|
| Variables nuevas | Distancia a los ríos principales y altura del terreno sobre el punto más cercano de esos ríos |
| Ríos principales | Líneas de OpenStreetMap llamadas Esmeraldas o Teaone (Tiaone) y las superficies de río |
| Resto | Igual que el modelo 3, con las dos variables añadidas; el VIF decide como siempre |
| Criterio | Diferencia media de AUC mayor de 0,03 y positiva en al menos 8 de 10 sorteos |

### Resultado

**No cumple: empeora.** AUC 0,737 frente a 0,772 y Brier 0,216 frente a 0,200; diferencia media −0,035, positiva en 0 de 10 sorteos. El VIF excluyó la elevación, por su relación con la altura sobre el río. No se probó forzarla a quedarse: sería ajustar tras ver el resultado.

Código: [ríos principales](../scripts/analisis/rios_principales.py).

## 16. Qué hacer después

Van ocho intentos y ninguno mejoró el modelo de forma creíble: dos de terreno (HAND y FABDEM), la prueba con los barrios de 2026, el radar Sentinel-1, otros algoritmos, las herramientas del artículo y los datos de toda la provincia (secciones 7 a 15). Seguir probando variantes sobre los mismos 77 registros no se recomienda: cada intento aumenta la probabilidad de aceptar una mejora debida al azar.

**Fuentes en línea ya revisadas y descartadas** (7 de diciembre de 2026):

- Copernicus EMS, EMSR870 (marzo de 2026): la zona de Esmeraldas figura sin producto entregado («Because of remote sensing limitations»); no hay polígono. Las activaciones de noviembre (EMSR936 y EMSR937) son de Guayas y Los Ríos.
- Informes de situación de la SGR, Nro. 31 a 38 (julio a septiembre de 2023): acumulan el mismo evento del 3 al 16 de junio de 2023, que el inventario ya contiene; no traen sectores nuevos ni coordenadas. No hay eventos posteriores a julio de 2023.
- Imágenes ópticas Sentinel-2 (Planetary Computer, 22 de octubre y 21, 24 y 29 de noviembre de 2026): sobre el área del modelo la nube y la sombra cubren entre el 84 % y el 100 % de las celdas en las cuatro fechas, incluida la imagen que el catálogo marca con 9 % de nubes (esa cifra es de toda la tesela). No se calculó ninguna inundación.
- ECU 911, base de emergencias (datos abiertos, hasta octubre de 2026): solo trae provincia, cantón y parroquia, sin coordenadas; en la parroquia Esmeraldas hay 1 llamada de inundación en septiembre y ninguna en octubre.
- Informes de situación por lluvias de la SGR de 2025 (por ejemplo el Nro. 26): describen desbordes por parroquia y «varios recintos», sin lugares ubicables en la ciudad; en la parroquia Esmeraldas registran 1 familia afectada.
- Disertación de la PUCE (2019): amenaza por análisis multicriterio, a escala 1:400 000 y por parroquia; es un modelo y no observaciones, por lo que no sirve como etiqueta.
- HDX: los productos de inundación recientes son EMSR936 (Guayas) y el de ADAM de marzo de 2025 (otra zona); ninguno cubre Esmeraldas.
- Prensa de septiembre a diciembre de 2026: nombra barrios, sin coordenadas ni mapas; seis son ubicables e independientes (sección 9).

El siguiente paso útil sigue siendo **cambiar las etiquetas** con información que solo tienen el GAD, Bomberos o la SGR:

1. Delimitar con los barrios y gestión de riesgos las **zonas que se inundan y las que no**, con geometría.
2. Anotar en cada una si es **desborde de río** o **anegamiento por lluvia**.
3. Reservar los eventos de 2026 como **prueba independiente**; hacen falta al menos 15 barrios o áreas independientes para un AUC y para reentrenar (sección 9).
4. Declarar el análisis antes de entrenar con los datos nuevos.

El sistema actual importa registros como puntos; usar zonas requiere ampliar la importación y el entrenamiento.

## Fuentes

1. Sen, D. y Das, S. (2026). *Geospatial AI for flood susceptibility mapping: a systematic literature review*. Frontiers in Environmental Science, 14. <https://www.frontiersin.org/journals/environmental-science/articles/10.3389/fenvs.2026.1896243/full>
2. MAG, mapa de susceptibilidad a inundaciones 2024 (metadatos). <https://balcon.mag.gob.ec/geonetwork/srv/api/records/ddfa46d8-a8ce-4a9f-8107-618047e8b29b>
3. MAG, memoria técnica del mapa. <http://geoportal.agricultura.gob.ec:8080/geonetwork/srv/api/records/ddfa46d8-a8ce-4a9f-8107-618047e8b29b/attachments/mt_susceptibilidad_inundacion_2024.pdf>
4. Copernicus Global Flood Monitoring, manual de producto. <https://extwiki.eodc.eu/gfm_assets/gfm4.0_pum_2025.pdf>
5. Datos Abiertos Ecuador, modelo digital del terreno. <https://datosabiertos.gob.ec/dataset/modelo-digital-del-terreno-mdt-de-ecuador>
6. MAG, gestor de descargas. <http://geoportal.agricultura.gob.ec/index.php/descarga-ortofotos>
7. Universidad Nacional del Sur, repositorio. <https://repositoriodigital.uns.edu.ar/bitstream/handle/123456789/6908/G%C3%93MEZ%20J.P._TESIS.pdf>
8. Estudio de riesgo de inundación de vías con aprendizaje automático (otro contexto). <https://arxiv.org/html/2108.13265>
9. Expreso, «Esmeraldas: más de 26 barrios afectados por las inundaciones». <https://www.expreso.ec/actualidad/esmeraldas-26-barrios-afectados-inundaciones-187930.html>
10. SGR, reportes de monitoreo. <https://www.gestionderiesgos.gob.ec/reportes-de-monitoreo-de-amenazas-y-eventos-peligrosos-2025/>
11. ASF, guía del producto ALOS PALSAR RTC. <https://media.asf.alaska.edu/uploads/RTC/rtc_product_guide_v1.2.pdf>
12. Hawker, L. y otros (2022). *A 30 m global map of elevation with forests and buildings removed*. Environmental Research Letters, 17, 024016. <https://iopscience.iop.org/article/10.1088/1748-9326/ac4d4f>
13. FABDEM V1-2, Universidad de Bristol. <https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn>

Las cifras de las secciones 1 a 3 sobre nuestros datos son cálculos propios con las mismas variables, parámetros y semilla del modelo 2; los diagnósticos no crearon ni cambiaron ningún modelo.
