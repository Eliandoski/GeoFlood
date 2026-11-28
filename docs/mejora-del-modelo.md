# Cómo mejorar el modelo: evidencia y opciones

Investigación del 28 de noviembre de 2026. El modelo principal obtiene **AUC-ROC 0,652 y Brier 0,256** en cinco particiones espaciales; la ERS pide **≥ 0,92 y ≤ 0,10** (RNF-CAL-002).

## Conclusiones

1. Con los datos y variables actuales la meta **no es alcanzable**.
2. Añadir **más registros del mismo tipo** no mostró mejora en el rango disponible.
3. No se encontró un **mapa oficial** ni una **fuente satelital** que cubra el área urbana.
4. Se probó añadir la variable HAND y **no mejoró** el modelo (sección 7).
5. Quedan opciones por probar: otro modelo de terreno, variables de inundación urbana y registros que describan zonas, no puntos. **Ninguna garantiza llegar a 0,92.**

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
| **Modelo digital de terreno del MAG / SigTierras** [5][6] | Terreno de 4 m en la Costa (10 m por descarga, según su ficha), licencia CC BY-SA. Resolvería además la restricción del DEM actual | Equipo: la descarga pide usuario; la resolución completa se solicita | Sin descargar ni evaluar |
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

El código del análisis (cálculo de HAND, sus pruebas y el guion que lo ejecuta) aún no está en el repositorio.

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

Las cifras de las secciones 1 a 3 sobre nuestros datos son cálculos propios con las mismas variables, parámetros y semilla del modelo 2; los diagnósticos no crearon ni cambiaron ningún modelo.
