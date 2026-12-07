# Operación

Guía para administrar GeoFlood-AI en producción.

## Cuentas y roles

En el panel: **Cuenta → Cuentas y roles** (rol `admin`).

- **Crear:** nombre, correo, contraseña inicial (botón *Generar una*) y al menos un rol. Entrega la contraseña por un medio seguro; cada persona la cambia en **Cuenta**.
- **Modificar o desactivar:** al desactivar se retiran los permisos al instante y se bloquea el ingreso. No se borra nada: el historial se conserva.
- **Olvido de contraseña:** la administración la restablece. No hay recuperación por correo (requiere configurar un servidor SMTP en Supabase).
- No puedes quitarte a ti mismo el rol de administración, y siempre debe quedar una cuenta administradora activa.

| Rol | Consultar | Importar y calcular | Publicar | Bitácora e incidentes | Cuentas |
|---|:-:|:-:|:-:|:-:|:-:|
| `admin` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `data_admin` | ✓ | ✓ | ✓ | ✓ | |
| `analyst` | ✓ | ✓ | | | |
| `risk_manager`, `planner` | ✓ | | | | |

## Del dato al mapa

1. **Importar** el perímetro y las capas, con su fuente y condiciones de uso.
2. **Variables:** calcular sobre la cuadrícula vigente.
3. **Modelo:** entrenar (los modelos nuevos usan el perfil de hiperparámetros regularizado). Revisar AUC-ROC, Brier, particiones, VIF y SHAP. El Brier de la población es una métrica adicional y no cambia la aceptación.
4. **Reporte** y **GeoJSON** desde el detalle del modelo.
5. **Publicar en el visor**, solo si el modelo está aceptado.

Cambiar el perímetro de referencia (publicar o importar otro) obliga a normalizar de nuevo los rásteres, recalcular y volver a entrenar.

## Publicación

Un mapa se publica solo si, a la vez: el modelo terminó, es de datos reales, **cumple AUC-ROC ≥ 0,92 y Brier ≤ 0,10**, tiene sus cinco clases y todas sus fuentes registran condiciones de uso. La base lo impide en cualquier otro caso. Solo puede haber un mapa publicado.

El público recibe la imagen de clases, la leyenda, la fecha, las métricas y las fuentes. Los GeoTIFF siguen siendo privados.

Antes de publicar cualquier capa o mapa, confirma que las condiciones de cada fuente lo permiten (ver [fuentes de datos](fuentes-de-datos.md)); el sistema comprueba que estén escritas, no que autoricen la publicación.

## Servicios para programas SIG

| Servicio | Dirección |
|---|---|
| WMS 1.3.0 y 1.1.1 | `https://geoflood-api-cup5.onrender.com/ogc/wms?service=WMS&request=GetCapabilities` |
| WFS 2.0.0 | `https://geoflood-api-cup5.onrender.com/ogc/wfs?service=WFS&request=GetCapabilities` |

Son públicos y entregan **solo lo publicado**: capas vectoriales y el mapa de susceptibilidad. WMS admite `CRS:84`, `EPSG:4326` y `EPSG:3857` en PNG; WFS entrega GML 3.2 o GeoJSON en WGS 84. `GetFeatureInfo` (WMS) responde en `text/plain` o `application/json` con las propiedades de la entidad bajo el píxel, sin geometría. No hay filtros OGC ni edición. Desde la migración `202612070001` el entrenamiento guarda los polígonos del mapa de clases (`class_polygons`); WFS y GeoJSON los leen de ahí. Los modelos anteriores, sin ese archivo, se vectorizan al consultar (unos 3 s). La primera solicitud tras un periodo sin visitas puede tardar un minuto.

## Respaldo y restauración

El respaldo incluye todas las tablas y archivos, **no** las cuentas de Supabase Auth (correos y contraseñas). Contiene los nombres de las cuentas: guárdalo en un lugar privado y nunca en GitHub.

Hace falta Python 3.12 o posterior (sin paquetes adicionales). Con `SUPABASE_URL` y `SUPABASE_SECRET_KEY` en el entorno, solo en un equipo de confianza:

```bash
python scripts/respaldo/respaldo.py crear datos/respaldos/AAAA-MM-DD
python scripts/respaldo/respaldo.py verificar datos/respaldos/AAAA-MM-DD
```

**Probar la restauración** sin tocar los datos (crea un esquema temporal, compara fila por fila y lo revierte):

```bash
python scripts/respaldo/respaldo.py ensayo datos/respaldos/AAAA-MM-DD
npx supabase@3.4.0 db query --linked -f datos/respaldos/AAAA-MM-DD/ensayo_restauracion.sql
```

El resultado debe indicar `con_diferencias: ninguna`. Hazlo sin cálculos en curso.

**Restaurar** en un proyecto nuevo:

1. Aplica las migraciones (`db push`) y crea las cuentas. Para recuperar nombres y roles deben tener el mismo identificador; si no, asígnalos de nuevo.
2. `python scripts/respaldo/respaldo.py restaurar CARPETA` y ejecuta `restaurar.sql` en el editor SQL del proyecto nuevo. Se niega a escribir sobre un proyecto con datos.
3. Apunta las variables al proyecto nuevo y ejecuta `python scripts/respaldo/respaldo.py subir CARPETA`.
4. Actualiza las direcciones en Render, Vercel y la política de contenido de `frontend/vercel.json`.

Prueba del 28 de noviembre de 2026: 24 tablas, 4 735 filas y 74 archivos (42,3 MB); la restauración de ensayo no mostró diferencias. La carga en un segundo proyecto **no se ha probado**.

**Frecuencia sugerida** (por acordar): después de cada importación o entrenamiento y, como mínimo, una vez por semana; conservar las cuatro últimas copias en dos lugares.

## Incidentes y cambios

**Cuenta → Bitácora e incidentes → Incidentes y cambios.** Registra caídas, errores y cambios de versión, y ciérralos con su resolución. No incluyas datos personales.

La bitácora guarda quién hizo cada operación y cuándo. No se puede modificar desde la aplicación.

## Disponibilidad

El plan gratuito de Render duerme el servicio tras 15 minutos sin visitas y puede reiniciarlo; Supabase pausa los proyectos gratuitos inactivos. **La meta de 99,5 % (RNF-CAL-004) no está garantizada ni medida.** Para medirla hace falta acordar el periodo y usar un monitor externo sobre `/health`; para cumplirla, un plan de pago.

## Autenticación

Se usa Supabase Auth con JWT firmados (ES256) que la API verifica con las claves públicas del proyecto. La ERS pide un proveedor OAuth2/OIDC externo (RF-015, RIE-SW-001): para añadirlo hay que registrar la aplicación en ese proveedor y activarlo en *Authentication → Sign In / Providers*; las cuentas seguirían necesitando un rol. **No está configurado.**

## Registro de experimentos

`GET /v1/experiments` (permiso de lectura, con sesión) devuelve una fila por modelo terminado, del más reciente al más antiguo, hasta 200: AUC-ROC y Brier (media, desviación, mínimo y máximo), el Brier a la prevalencia de la población con su habilidad (métrica adicional que no decide la aceptación), el perfil de hiperparámetros, si se aceptó, registros y celdas usados, semilla, tamaño de bloque, franja, exclusión, razón de negativos, repeticiones, umbral VIF, variables incluidas y excluidas (con el motivo), versiones de capa de entrada y versiones de GeoFlood y LightGBM. Con `?format=csv` se descarga para abrirlo en una hoja de cálculo (UTF-8 con BOM). No guarda nada nuevo: reúne lo que cada entrenamiento ya registra. No sustituye a DVC o MLflow en lo que estos añaden (versionar archivos grandes, interfaz propia), que exigirían un servicio y un almacenamiento aparte.

## Archivos derivados sin registro

Si un trabajo se cae a mitad (reinicio del servicio, corte), puede dejar en Storage archivos de `processed/`, `runs/` o `models/` que ninguna tabla registra; cuando el trabajo falla con normalidad, el servicio los borra. `scripts/verify/derivados_sin_registro.sql` es un informe **de solo lectura** que los cuenta, separando los de más de un día (los más recientes pueden ser de un trabajo en curso), y que también avisa de registros cuyo archivo falta. No borra nada: si aparecen archivos sin registro, se revisan y se eliminan desde el panel de Storage. Revisado el 7 de diciembre de 2026: 116 archivos derivados, todos registrados, y ningún registro sin archivo.
