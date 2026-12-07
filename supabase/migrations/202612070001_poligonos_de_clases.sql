-- Polígonos del mapa de clases preparados durante el entrenamiento.
--
-- WFS y la exportación GeoJSON vectorizaban el ráster de clases en cada consulta (unos 3 s para el
-- perímetro PUGS). El entrenamiento guarda ahora el resultado como un archivo más del modelo.
-- Solo cambia la lista de tipos de archivo admitidos; los modelos anteriores siguen funcionando
-- porque, si no tienen este archivo, el servicio lo calcula al consultar.

alter table public.model_assets drop constraint model_assets_kind_check;
alter table public.model_assets add constraint model_assets_kind_check
  check (kind in ('model', 'dataset', 'contributions', 'class_polygons'));
