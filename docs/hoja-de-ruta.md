# Lo que falta

Estado al 28 de noviembre de 2026: los cinco módulos y las funciones transversales de la ERS están **en producción**. Falta que el modelo alcance la calidad exigida, algunas verificaciones y gestiones que dependen del equipo. Detalle por requisito en [trazabilidad](trazabilidad.md).

## 1. La calidad del modelo (lo principal)

El modelo no cumple la meta (AUC-ROC 0,652 frente a 0,92; Brier 0,256 frente a 0,10), así que no hay mapa que publicar. Cambiar parámetros hasta que la cifra suba no es una solución: invalida la evaluación. Lo que puede mejorarlo son los datos:

| Acción | Por qué |
|---|---|
| Pedir a la SGR registros posteriores a julio de 2023, con precisión y extensión | Hoy hay 75 celdas con registros, que además marcan el lugar reportado y no la zona inundada |
| Revisar los puntos con personas que conozcan los barrios y levantar zonas que **no** se inundan | Que no haya registro no prueba que no se inunde |
| Datos de alcantarillado y drenaje urbano | La mayoría de eventos se atribuyen a lluvias |
| Precipitación (INAMHI) | Falta en el modelo; con estaciones lejanas aportaría poco detalle espacial |
| Elevación más detallada y reciente | El DEM actual es de 2010, remuestreado y de uso restringido |

El [análisis sin variables de vías](datos-geoespaciales.md) sugiere que parte de la poca capacidad del modelo viene de dónde se reportan los eventos.

Con los datos actuales no es razonable esperar 0,92. Conviene presentar el resultado como está y acordar con quien dirige el proyecto si la meta se mantiene.

## 2. Gestiones del equipo

- Límite urbano municipal oficial (GAD de Esmeraldas).
- Confirmar si las condiciones del DEM permiten alojarlo en la nube y publicar mapas derivados; alternativa: Copernicus DEM de 30 m.
- Revisar las condiciones del área censal del INEC antes de publicarla.
- Validar con hidrología el radio de densidad, la resolución hidrológica y el muestreo.
- Registrar un proveedor OAuth2/OIDC si se exige (RF-015).
- Acordar carga de referencia, periodo de disponibilidad, frecuencia de respaldo y protocolo de usabilidad.

## 3. Verificaciones pendientes

- Comparar las variables con QGIS o SAGA (RF-005).
- Importar Sentinel-1 y un ráster de precipitación reales (RF-001).
- Abrir WMS, WFS y las exportaciones en QGIS.
- Probar en teléfonos y otros navegadores.
- Prueba de usabilidad con analistas.
- Restaurar un respaldo en un segundo proyecto.
- Medir la disponibilidad.

## 4. Mejoras posibles

- Preparar los polígonos del mapa durante el entrenamiento, para que WFS y GeoJSON respondan al instante.
- `GetFeatureInfo` en WMS.
- Registro de experimentos con MLflow o DVC.
- Extremo a extremo automático de los módulos 3 a 5.
- Recuperación de contraseña por correo (requiere servidor SMTP).
- Limpieza de derivados sin registro.
