# Lo que falta

Estado al 28 de noviembre de 2026: los cinco módulos y las funciones transversales de la ERS están **en producción**. Falta que el modelo alcance la calidad exigida, algunas verificaciones y gestiones que dependen del equipo. Detalle por requisito en [trazabilidad](trazabilidad.md).

## 1. La calidad del modelo (lo principal)

El modelo no cumple la meta (AUC-ROC 0,652 frente a 0,92; Brier 0,256 frente a 0,10), así que no hay mapa que publicar. Cambiar parámetros hasta que la cifra suba no es una solución: invalida la evaluación. La [investigación del 28 de noviembre](mejora-del-modelo.md) concluye que añadir más registros del mismo tipo no mostró mejora, y la variable HAND, [declarada antes de evaluarla](mejora-del-modelo.md#7-análisis-declarado-hand), tampoco (diferencia de AUC-ROC de −0,007). Cambiar el terreno por [FABDEM](mejora-del-modelo.md#8-análisis-declarado-terreno-fabdem) tampoco (−0,019). Lo que queda por probar, empezando por las etiquetas, es:

| Acción | Por qué |
|---|---|
| Zonas inundadas y no inundadas levantadas con los barrios, separando río y lluvia | Los puntos actuales marcan el lugar reportado |
| Datos de alcantarillado y drenaje urbano | La mayoría de eventos se atribuyen a lluvias |
| Registros posteriores a julio de 2023 (SGR) | Servirían como prueba independiente |
| Modelo digital de terreno del MAG o SigTierras | Más detallado y con licencia abierta (CC BY-SA); pide usuario. Menor prioridad tras la prueba con FABDEM |

El [análisis sin variables de vías](datos-geoespaciales.md) sugiere que parte de la poca capacidad del modelo viene de dónde se reportan los eventos.

Con los datos actuales no es razonable esperar 0,92. Conviene presentar el resultado como está y acordar con quien dirige el proyecto si la meta se mantiene.

Actualización del 2 de diciembre: sobre el [límite PUGS 2024](limite-urbano.md) el modelo da AUC-ROC 0,772 y Brier 0,200. Sigue sin cumplir, y la subida se debe en buena parte al cambio de área. Las cifras anteriores de este apartado son del área censal.

Actualización del 7 de diciembre: el remuestreo de modelos de elevación en grados ya compara el píxel en metros (antes lo hacía contra grados y siempre promediaba); no cambia el modelo vigente, que usa ALOS en metros. Las inundaciones del 5 y 6 de diciembre de 2026 en la ciudad (río Teaone) solo se pudieron contrastar de forma cualitativa: la prensa nombra barrios, sin coordenadas ni mapas. De tres barrios ubicables en OpenStreetMap, el mapa marcó Las 50 Casas como muy alta (0,80) y La Tolita 1 y Codesa como alta (0,61 y 0,57); solo La Tolita 1 es independiente de los registros de entrenamiento. No sirve para calcular métricas ni para reentrenar. Para una prueba cuantitativa hacen falta las áreas inundadas del GAD, Bomberos o la SNGRE, o un polígono de Copernicus EMS (EMSR870, sin confirmar su cobertura de Esmeraldas).

Actualización del 7 de diciembre (tarde): se probaron cinco vías más con los datos disponibles y ninguna subió el AUC de forma creíble (0,772; Brier 0,200). Barrios inundados de 2026: seis independientes, percentil mediano 75,4. Radar Sentinel-1 del 5 de diciembre: solo 13 celdas detectadas, porque no ve el agua entre edificios. Tres algoritmos más regularizados: el mejor +0,016 de AUC. EMSR870 no entregó producto para Esmeraldas y los informes de la SGR de julio a septiembre de 2023 repiten el evento de junio, ya incluido en el inventario. Detalle en [mejora del modelo](mejora-del-modelo.md), secciones 9 a 12. Para avanzar hacen falta las áreas inundadas con geometría del GAD, Bomberos o la SGR.

## 2. Gestiones del equipo

- Confirmar con el GAD el sistema de referencia y las superficies del [límite PUGS 2024](limite-urbano.md), y pedir la capa oficial.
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

- Recuperación de contraseña por correo (requiere servidor SMTP).
