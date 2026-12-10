# Sensibilidad del modelo a 27 registros de ubicación dudosa

9 de diciembre de 2026. Experimento local según [PLAN.md](PLAN.md), escrito antes de ejecutar. No se tocó producción, el inventario original ni ninguna coordenada, y no se usaron eventos de 2024-2026.

## Respuesta corta

- **El rendimiento no cambia de forma apreciable.** Sobre las mismas celdas de prueba, el AUC pasa de 0,804 a 0,806.
- **La subida de 0,772 a 0,803 que se ve evaluando cada modelo con sus propios datos es engañosa:** viene de retirar de la prueba ejemplos difíciles, no de un modelo mejor.
- **El mapa sí cambia más de lo que explica el azar.**
- **B es preferible por calidad de datos, no por rendimiento.**

## Fase 1. Qué se excluyó

| | A | B |
|---|---:|---:|
| Registros | 123 | 96 |
| Registros en celdas utilizables | 92 | 79 |
| Celdas positivas | 77 | 71 |
| Bloques de 1 km con positivas | 29 | 27 |
| Positivas por partición | 15, 15, 16, 15, 16 | 12, 15, 14, 14, 16 |
| Celdas negativas por sorteo | 77 | 71 |

Los 27 identificadores coinciden con la auditoría. Solo **13** caen en celdas utilizables, y se reducen a **6 celdas**:

| Celda (fila, columna) | Registros | Motivo | Partición |
|---|---|---|---:|
| 507, 514 | 242, 2886, 2947, 2948, 13065, 13100, 13246, 19682 | Punto de relleno | 0 |
| 280, 465 | 16555 | Duda media | 3 |
| 188, 566 | 61104 | Duda media | 0 |
| 185, 568 | 12674 | Punto de zona | 0 |
| 101, 634 | 48257 | Duda alta | 2 |
| 96, 620 | 2741 | Punto de zona | 2 |

El segundo punto de relleno, con 14 registros, cae fuera del área utilizable: no aportaba ninguna celda positiva. Los otros 14 registros excluidos solo cambian dónde pueden sortearse negativas. Detalle en [identificadores_excluidos.csv](identificadores_excluidos.csv).

La proporción de clases sigue en 1:1 y los bloques siguen siendo viables. No se cambió ningún parámetro.

## Fases 2 y 3. Reproducción

A reproduce el modelo guardado: AUC 0,7723, Brier 0,2003, diferencia máxima de probabilidad 0 y las mismas clases en el 100 % de las celdas.

## Fase 4. Comparación

**Propia:** cada escenario con sus ejemplos. **Común (la que decide):** los dos puntúan las mismas 71 positivas y las mismas negativas. Promedio de 10 sorteos, corte 0,5.

| Métrica | Propia A | Propia B | Común A | Común B | B − A (común) | Sorteos B mayor / menor |
|---|---:|---:|---:|---:|---:|---:|
| Accuracy | 0,695 | 0,723 | 0,718 | 0,730 | +0,012 | 6 / 3 |
| Precision | 0,699 | 0,721 | 0,718 | 0,733 | +0,014 | 6 / 4 |
| Recall | 0,688 | 0,727 | 0,720 | 0,727 | +0,007 | 4 / 5 |
| F1 | 0,693 | 0,724 | 0,718 | 0,729 | +0,011 | 6 / 4 |
| ROC-AUC | 0,772 | 0,803 | 0,804 | 0,806 | +0,002 | 7 / 3 |
| PR-AUC | 0,746 | 0,758 | 0,772 | 0,758 | −0,014 | 3 / 7 |
| Brier (menor es mejor) | 0,200 | 0,186 | 0,184 | 0,184 | +0,001 | 5 / 5 |

Matriz de confusión (promedio por sorteo):

| | Propia A | Propia B | Común A | Común B |
|---|---:|---:|---:|---:|
| Inundada, predicha inundada | 53,0 | 51,6 | 51,1 | 51,6 |
| Inundada, predicha no inundada | 24,0 | 19,4 | 19,9 | 19,4 |
| No inundada, predicha inundada | 22,9 | 20,0 | 20,1 | 18,9 |
| No inundada, predicha no inundada | 54,1 | 51,0 | 50,9 | 52,1 |

**Criterio:** diferencia de AUC mayor de 0,03 y constante en 8 de 10 sorteos. Resultado +0,002: **no se cumple**.

**Control:** quitar 6 celdas cualesquiera cambia el AUC entre −0,017 y +0,016 (95 % de 200 repeticiones). El +0,002 queda dentro.

**Variante secundaria** (sin negativas junto a los registros retirados): 0,825, es decir +0,021 sobre A. No llega al umbral. Solo difiere de B en el 1 % de las celdas donde se sortean negativas y aun así se separa 0,019, lo que muestra cuánto pesa el sorteo.

Por partición y por bloque: [resultados_por_particion.csv](resultados_por_particion.csv) y [resultados_por_bloque.csv](resultados_por_bloque.csv). En 67 de las 120 filas por bloque el AUC **no es calculable**, porque el bloque solo tiene una clase. La partición 1 es la más débil en los dos escenarios (AUC 0,61 a 0,68).

## Fase 5. Mapas

Mismos cortes de Jenks (los de A). Mapas: [A](mapas/escenario_A.png), [B](mapas/escenario_B.png) y [diferencias](mapas/diferencias_B_menos_A.png).

| Clase | A (% del área) | B, cortes de A | B, cortes propios |
|---|---:|---:|---:|
| Muy baja | 32,3 | 41,8 | 39,8 |
| Baja | 18,1 | 12,2 | 14,2 |
| Media | 16,7 | 13,7 | 14,8 |
| Alta | 18,4 | 17,4 | 17,7 |
| Muy alta | 14,5 | 14,9 | 13,4 |

| Celdas que cambian respecto de A | B | Quitar 6 al azar | Solo otro sorteo |
|---|---:|---:|---:|
| De clase | **28,1 %** (8,0 % sube, 20,1 % baja) | 19,6 % (14,9 a 24,4) | 18,9 % (15,7 a 21,9) |
| Dos clases o más | **1,19 %** | 0,11 % (máx. 0,42) | 0,04 % (máx. 0,12) |
| Diferencia media de probabilidad | **0,068** | 0,040 (máx. 0,048) | 0,038 (máx. 0,044) |

Las dos columnas de referencia se añadieron **después** de ver el resultado (20 repeticiones cada una, [control_mapa.py](control_mapa.py)).

Zonas más grandes que cambian (barrio de OpenStreetMap más cercano; con distancias grandes el nombre solo orienta):

| Sentido | Hectáreas | Barrio más cercano | A cuánto del barrio |
|---|---:|---|---:|
| Baja | 95,8 | Puerto Balao | 2,1 km |
| Baja | 45,2 | Ciudadela Estupiñán | 0,2 km |
| Baja | 26,8 | Puerto Balao | 1,9 km |
| Sube | 26,0 | Palmera Real | 0,4 km |
| Sube | 25,9 | Gatazo | 0,3 km |
| Baja | 25,3 | Lucha de los Pobres | 0,1 km |

Lista completa en [zonas_que_cambian.csv](zonas_que_cambian.csv) y cruce de clases en [matriz_de_cambio_de_clase.csv](matriz_de_cambio_de_clase.csv).

## Fase 6. Las seis preguntas

1. **¿Cuánto cambia el rendimiento?** Prácticamente nada: +0,002 de AUC en condiciones iguales.
2. **¿Qué mejora y qué empeora?** Suben un poco accuracy, precision, recall y F1; baja PR-AUC; el Brier queda igual. Ningún cambio es constante en 8 de 10 sorteos.
3. **¿Qué zonas cambian?** Sobre todo bajan las laderas y la zona norte y centro; suben partes del sur, como Gatazo.
4. **¿Cuántas celdas inundadas se pierden?** 6 de 77.
5. **¿Es sensible a los errores de la fuente?** En las métricas, no se detecta. En el mapa, sí: los tres indicadores superan el máximo de las repeticiones al azar.
6. **¿Qué escenario es más confiable?** **B**, porque no aprende de ubicaciones que se sabe que son de relleno. No porque rinda más, y sin pruebas de que su mapa sea más acertado.

## Problemas metodológicos detectados

1. **Comparar cada modelo con su propia prueba infla la mejora** (+0,030). El 0,803 no debe presentarse como avance.
2. **El mapa es inestable aunque no cambien los datos:** otro sorteo de negativas cambia de clase cerca del 19 % de las celdas. Afecta al modelo en producción, y las clases deberían leerse como orientativas.
3. **La prueba común no incluye las 6 celdas retiradas**, así que no dice qué modelo acierta en esos lugares.
4. **Las particiones de B se fijaron a las de A.** Si se importa el inventario depurado en el sistema, este repartirá los bloques de nuevo y las cifras serán otras.
5. **Parte de la clasificación de «dudoso» es juicio** (5 de los 27 no están en puntos de relleno), y puede haber errores no detectados en los 96 restantes.
6. Con 71 a 77 positivas, diferencias de menos de 0,02 de AUC no se distinguen del azar.

## Archivos

- [PLAN.md](PLAN.md), `configuracion.json` (parámetros, particiones y huellas de las entradas) y `resumen.json`
- `datos/`: copia del inventario original y versión depurada
- `resultados/`: probabilidades, clases, modelos y predicciones de cada escenario
- [metricas_comparativas.csv](metricas_comparativas.csv), `distribucion_jenks.csv`, `control_aleatorio.csv`, `control_mapa.csv`

Para repetirlo: `python experimentos/sensibilidad_espacial_2026/ejecutar.py` y después `control_mapa.py`.

En el repositorio no se versionan `datos/`, los rásteres ni los modelos: se regeneran con el guion.
