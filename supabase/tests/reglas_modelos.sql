-- Reglas del módulo 3. Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_modelos.sql
begin;

do $$
declare
  u uuid := gen_random_uuid(); lector uuid := gen_random_uuid(); v_source uuid; v_layer uuid;
  v_perimeter uuid := gen_random_uuid(); v_inventory uuid := gen_random_uuid(); v_mask uuid := gen_random_uuid();
  v_grid uuid; v_run uuid; v_model uuid; ctx jsonb; resultado jsonb;
begin
  if exists (select 1 from public.models where status in ('queued', 'running')) then
    raise exception 'FALLO: hay un entrenamiento en curso; repite la prueba cuando termine';
  end if;
  insert into auth.users (id, email) values (u, 'sql-modelo@geoflood.test'), (lector, 'sql-lector@geoflood.test');
  perform public.grant_role('sql-modelo@geoflood.test', 'analyst');
  perform public.grant_role('sql-lector@geoflood.test', 'planner');
  insert into public.data_sources (name) values ('SQL modelo') returning id into v_source;

  -- La nueva categoría se admite como ráster y se crea desde la función de carga.
  perform public.create_upload(u, jsonb_build_object('category', 'water_mask', 'layer_name', 'SQL agua',
    'source_name', 'SQL modelo', 'source_date', '2026-01-01', 'filename', 'agua.tif', 'size_bytes', 1,
    'value_type', 'categorical', 'is_test_material', true));
  if not exists (select 1 from public.layers where name = 'SQL agua' and data_type = 'raster') then
    raise exception 'FALLO: la máscara de agua debe ser ráster';
  end if;
  begin
    insert into public.layers (category, data_type, name) values ('water_mask', 'vector', 'SQL mal');
    raise exception 'FALLO: se aceptó una máscara de agua vectorial';
  exception when check_violation then null;
  end;

  -- Perímetro más reciente y publicado: pasa a ser la cuadrícula de referencia dentro de la transacción.
  insert into public.layers (category, data_type, name) values ('perimeter', 'vector', 'SQL perímetro')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, license_terms,
    status, upload_path, original_filename, declared_size_bytes, published_at, created_at)
  values (v_perimeter, v_layer, 'vector', 1, v_source, '2026-01-01', 'SQL', 'valid', 'uploads/sql/p.geojson',
    'p.geojson', 1, now(), now() + interval '1 day');
  insert into public.layer_features (layer_version_id, feature_index, geom)
  values (v_perimeter, 0, extensions.st_setsrid(extensions.st_makeenvelope(-79.66, 0.95, -79.64, 0.97), 4326));
  insert into public.grids (perimeter_version_id, epsg, resolution_m, min_x, min_y, max_x, max_y, width, height, cells_inside)
  values (v_perimeter, 32617, 12.5, 0, 0, 1250, 1250, 100, 100, 10000) returning id into v_grid;

  insert into public.layers (category, data_type, name) values ('flood_inventory', 'vector', 'SQL inventario')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, status,
    upload_path, original_filename, declared_size_bytes, is_test_material)
  values (v_inventory, v_layer, 'vector', 1, v_source, '2026-01-01', 'valid', 'uploads/sql/i.geojson', 'i.geojson', 1, false);
  insert into public.layer_assets (layer_version_id, kind, bucket, object_path, size_bytes, sha256, content_type)
  values (v_inventory, 'original', 'geodata', 'uploads/sql/i.geojson', 1, repeat('a', 64), 'application/geo+json');
  insert into public.layer_assets (layer_version_id, kind, bucket, object_path, size_bytes, sha256, content_type, derived_from)
  select v_inventory, 'processed_vector', 'geodata', 'processed/sql/i.gpkg', 1, repeat('b', 64), 'application/geopackage+sqlite3', id
  from public.layer_assets where layer_version_id = v_inventory and kind = 'original';

  insert into public.layers (category, data_type, name) values ('water_mask', 'raster', 'SQL agua válida')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, status,
    upload_path, original_filename, declared_size_bytes, is_test_material, value_type)
  values (v_mask, v_layer, 'raster', 1, v_source, '2026-01-01', 'valid', 'uploads/sql/w.tif', 'w.tif', 1, true, 'categorical');
  insert into public.layer_assets (layer_version_id, kind, bucket, object_path, size_bytes, sha256, content_type)
  values (v_mask, 'original', 'geodata', 'uploads/sql/w.tif', 1, repeat('c', 64), 'image/tiff');

  insert into public.analysis_runs (grid_id, status, requested_by) values (v_grid, 'succeeded', u) returning id into v_run;
  insert into public.run_variables (run_id, code, name, unit, bucket, object_path, size_bytes, sha256, preview_path,
    preview_bounds, scale, stats)
  select v_run, c, c, 'm', 'geodata', 'runs/sql/' || c || '.tif', 1, repeat('d', 64), 'runs/sql/' || c || '.png',
    array[0, 0, 1, 1]::double precision[], '{}', '{}' from unnest(array['spi', 'elevacion']) as c;

  begin
    perform public.request_model(lector, jsonb_build_object('variables_run_id', v_run, 'flood_inventory_version_id', v_inventory));
    raise exception 'FALLO: un rol de consulta entrenó un modelo';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.request_model(u, jsonb_build_object('variables_run_id', v_run, 'flood_inventory_version_id', v_mask));
    raise exception 'FALLO: una máscara se aceptó como inventario';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.request_model(u, jsonb_build_object('variables_run_id', v_run, 'flood_inventory_version_id', v_inventory,
      'repetitions', 500));
    raise exception 'FALLO: se aceptó un parámetro fuera de rango';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;

  v_model := public.request_model(u, jsonb_build_object('variables_run_id', v_run,
    'flood_inventory_version_id', v_inventory, 'water_mask_version_id', v_mask));
  if not (select is_test_material and (parameters ->> 'buffer_m')::integer = 250
          and (parameters ->> 'vif_threshold')::numeric = 5 from public.models where id = v_model) then
    raise exception 'FALLO: valores por defecto o marca de prueba incorrectos';
  end if;
  begin
    perform public.request_model(u, jsonb_build_object('variables_run_id', v_run, 'flood_inventory_version_id', v_inventory));
    raise exception 'FALLO: se aceptaron dos entrenamientos a la vez';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    delete from public.analysis_runs where id = v_run;
    raise exception 'FALLO: se borró un cálculo usado por un modelo';
  exception when foreign_key_violation or restrict_violation then null;
  end;

  ctx := public.claim_model(v_model);
  if ctx -> 'variables' -> 0 ->> 'code' <> 'elevacion' then raise exception 'FALLO: orden de variables'; end if;
  if (select x -> 'asset' ->> 'object_path' from jsonb_array_elements(ctx -> 'inputs') x
      where x ->> 'role' = 'flood_inventory') <> 'processed/sql/i.gpkg'
     or (select x -> 'asset' ->> 'object_path' from jsonb_array_elements(ctx -> 'inputs') x
      where x ->> 'role' = 'water_mask') <> 'uploads/sql/w.tif' then
    raise exception 'FALLO: archivos de entrada equivocados';
  end if;
  if public.claim_model(v_model) is not null then raise exception 'FALLO: el entrenamiento se tomó dos veces'; end if;

  begin
    perform public.complete_model(v_model, '{"variables": [], "metrics": []}');
    raise exception 'FALLO: se cerró un entrenamiento incompleto';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  resultado := jsonb_build_object(
    'variables', jsonb_build_array(jsonb_build_object('code', 'elevacion', 'name', 'Elevación', 'unit', 'm',
      'included', true, 'vif', 1.2, 'reason', null, 'excluded_in_folds', 0)),
    'metrics', jsonb_build_array(
      jsonb_build_object('scope', 'fold', 'draw', 0, 'fold', 0, 'auc', 0.6, 'brier', 0.25, 'test_positives', 5,
        'test_negatives', 5, 'train_positives', 15, 'train_negatives', 15, 'variables', jsonb_build_array('elevacion')),
      jsonb_build_object('scope', 'pooled', 'draw', 0, 'fold', null, 'auc', 0.6, 'brier', 0.25, 'test_positives', 25,
        'test_negatives', 25, 'train_positives', null, 'train_negatives', null, 'variables', jsonb_build_array())),
    'assets', jsonb_build_array(
      jsonb_build_object('kind', 'model', 'bucket', 'geodata', 'object_path', 'models/sql/m.json', 'size_bytes', 1, 'sha256', repeat('e', 64)),
      jsonb_build_object('kind', 'dataset', 'bucket', 'geodata', 'object_path', 'models/sql/d.csv', 'size_bytes', 1, 'sha256', repeat('f', 64))),
    'maps', jsonb_build_array(jsonb_build_object('kind', 'probability', 'bucket', 'geodata', 'object_path', 'models/sql/p.tif',
      'size_bytes', 1, 'sha256', repeat('1', 64), 'preview_path', 'models/sql/p.png',
      'preview_bounds', jsonb_build_array(0, 0, 1, 1), 'scale', '{}'::jsonb, 'stats', '{"min": 0, "max": 1}'::jsonb)),
    'summary', '{"target": {"met": false}}'::jsonb);
  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{maps,0,stats,max}', '1.5'));
    raise exception 'FALLO: se aceptó una probabilidad mayor que 1';
  exception when check_violation then null;
  end;
  perform public.complete_model(v_model, resultado);
  if (select status from public.models where id = v_model) <> 'succeeded'
     or (select count(*) from public.model_metrics where model_id = v_model) <> 2
     or not exists (select 1 from public.audit_log where entity_id = v_model::text and action = 'model.trained') then
    raise exception 'FALLO: el cierre no registró todo';
  end if;

  perform set_config('request.jwt.claims', jsonb_build_object('sub', lector, 'role', 'authenticated')::text, true);
  set local role authenticated;
  if not exists (select 1 from public.maps where model_id = v_model) then
    raise exception 'FALLO: un rol de consulta debe ver los modelos';
  end if;
  begin
    update public.models set summary = '{}' where id = v_model;
    raise exception 'FALLO: el navegador modificó un modelo';
  exception when insufficient_privilege then null;
  end;
  reset role;
  if has_table_privilege('anon', 'public.models', 'SELECT') or has_table_privilege('anon', 'public.maps', 'SELECT')
     or has_function_privilege('authenticated', 'public.request_model(uuid, jsonb, integer)', 'EXECUTE')
     or has_function_privilege('anon', 'public.claim_model(uuid)', 'EXECUTE')
     or has_function_privilege('authenticated', 'public.create_upload(uuid, jsonb)', 'EXECUTE') then
    raise exception 'FALLO: permisos de más';
  end if;
end $$;

select 'OK: categoría, parámetros, cierre transaccional, trazabilidad y permisos del módulo 3' as resultado;
rollback;
