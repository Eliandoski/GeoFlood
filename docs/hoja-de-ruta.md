# Hoja de ruta

Estado: el módulo 2 está **en producción**. El módulo 3 (fases 3 y 4) está **en producción**, entrena sin precipitación y [no alcanza la meta de la ERS](datos-geoespaciales.md). La fase 5 (clases y SHAP) está **en producción**, salvo su publicación en el visor, que corresponde con la fase 6 y sigue pendiente.

## Antes de empezar

- Obtener el **límite urbano municipal oficial** (hoy la referencia es el área censal del INEC).
- Reunir datos reales con condiciones de uso: DEM (ALOS PALSAR 12,5 m), Sentinel-1/2, precipitación, cauces, red vial e inventario histórico.
- Ampliar el DEM **más allá del perímetro** (ver fase 2).

## Fase 2 · Variables geoespaciales (RF-005)

Nuevo tipo de trabajo `features` en el mismo worker. Los 512 MB y 0,1 CPU de Render gratuito probablemente no alcancen para esta fase ni para el entrenamiento: habrá que usar un plan mayor, Cloud Run Jobs o un equipo de cómputo externo. Entradas: versiones concretas de capas válidas; salidas: capas derivadas versionadas sobre la cuadrícula de referencia.

| Variable | Cálculo | Notas |
|---|---|---|
| Elevación, pendiente | DEM | Acondicionar el DEM (relleno de depresiones) |
| TWI | ln(a / tan β) | `a`: área de captación específica; fijar pendiente mínima |
| SPI | a · tan β | Mismas condiciones que TWI |
| NDVI | (B8 − B4) / (B8 + B4) | Registrar qué banda es cada una al importar |
| NDBI | (B11 − B8) / (B11 + B8) | B11 es de 20 m |
| Distancia a cauces y vías | **Implementado** | Ver datos geoespaciales |
| Densidad de drenaje y vial | **Implementado** | Radio por validar |
| Precipitación | Acumulados o máximos | Definir periodo con hidrología |

**Importante:** hoy los rásteres normalizados se recortan al perímetro. La acumulación de flujo, las distancias y las densidades necesitan datos de la cuenca aportante y de un margen exterior. Deben calcularse desde los **originales** (que se conservan) sobre una ventana ampliada y recortarse al final.

Ya existen las tablas de ejecuciones (`analysis_runs`, `run_inputs`, `run_variables`). Falta registrar el metadato de bandas por versión satelital.

Aceptación: comparar cada variable con un cálculo de referencia en QGIS o SAGA.

## Fase 3 · Etiquetas históricas

1. Exigir en el inventario fecha del evento, fuente y precisión posicional.
2. Revisar duplicados y eventos fuera del perímetro.
3. Convertir a celdas positivas en la cuadrícula.
4. Definir las **no inundadas**: criterio de muestreo, distancia de exclusión alrededor de los positivos y proporción de clases. Es la decisión que más condiciona las métricas: debe aprobarla el equipo de hidrología y quedar registrada.
5. Versionar el conjunto de entrenamiento (celdas, variables, etiqueta, bloque y semilla).

## Fase 4 · Modelo (RF-006 a RF-008)

- **VIF** antes de entrenar; umbral configurable (a validar, p. ejemplo 5 o 10) y registro de las variables excluidas.
- **LightGBM** con **cinco particiones espaciales**:
  - bloques definidos según el alcance de la autocorrelación espacial (variograma);
  - `GroupKFold` por bloque, con franja de separación entre entrenamiento y evaluación;
  - VIF, selección de hiperparámetros y calibración ajustados solo con los datos de entrenamiento de cada partición, para evitar fugas.
- Métricas por partición y agregadas: AUC-ROC y Brier, además de la proporción de clases.
- Meta de la ERS (RNF-CAL-002): AUC-ROC ≥ 0,92 y Brier ≤ 0,10 en bloques independientes. Es una **meta por comprobar**; si no se alcanza, el modelo no se acepta y no se ajusta la evaluación para lograrla.
- Reproducibilidad (RNF-CAL-007): semilla fija, versiones de datos e hiperparámetros; MLflow o DVC.
- Inferencia: probabilidad entre 0 y 1 en las celdas válidas, NoData en el resto.

Tablas nuevas: `models`, `model_metrics`, `maps`.

## Fase 5 · Mapas y explicación (RF-009, RF-010)

- Mapa de probabilidad continua (GeoTIFF optimizado para la nube).
- Cinco clases con **Jenks** (muy baja, baja, media, alta, muy alta), guardando los cortes junto al mapa. Si se comparan versiones, indicar que los cortes cambian.
- **SHAP** con `TreeExplainer`: importancia global y contribuciones por celda consultada, asociadas al modelo y la ejecución. Aclarar que explican al modelo, no demuestran causalidad.
- Publicación: decidir entre teselas ráster generadas en el job o polígonos por clase; leyenda de cinco clases, fecha y versión del modelo en el visor.

## Fase 6 · Consulta, exportación y operación

- Reportes y exportación GeoTIFF y GeoJSON (RF-012).
- WMS/WFS (RIE-SW-002, RNF-RES-003): evaluar GeoServer o `pg_featureserv` con un servicio de teselas.
- Pantalla de cuentas y de bitácora (RF-014, RF-016).
- Respaldo y restauración probados de base y Storage (RNF-BDD-004).
- Medición de rendimiento y disponibilidad con condiciones acordadas.
- Limpieza de derivados huérfanos y alertas de trabajos fallidos.

## Decisiones pendientes

Fuentes y calidad de los datos originales, umbral de VIF, tamaño de bloque, muestreo de celdas no inundadas, hardware y carga de referencia, periodicidad de actualización, respaldo y retención, y condiciones de publicación.
