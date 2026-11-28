-- Reglas del módulo 4. Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_mapas.sql
begin;

do $$
declare
  u uuid := gen_random_uuid(); v_source uuid; v_layer uuid; v_perimeter uuid := gen_random_uuid();
  v_grid uuid; v_run uuid; v_model uuid; base jsonb; clases jsonb; resultado jsonb;

  -- Un modelo en ejecución sobre la cuadrícula de la prueba.
begin
  if exists (select 1 from public.models where status in ('queued', 'running')) then
    raise exception 'FALLO: hay un entrenamiento en curso; repite la prueba cuando termine';
  end if;
  insert into auth.users (id, email) values (u, 'sql-mapas@geoflood.test');
  perform public.grant_role('sql-mapas@geoflood.test', 'planner');
  insert into public.data_sources (name) values ('SQL mapas') returning id into v_source;
  insert into public.layers (category, data_type, name) values ('perimeter', 'vector', 'SQL perímetro mapas')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, license_terms,
    status, upload_path, original_filename, declared_size_bytes)
  values (v_perimeter, v_layer, 'vector', 1, v_source, '2026-01-01', 'SQL', 'valid', 'uploads/sql/m.geojson', 'm.geojson', 1);
  insert into public.grids (perimeter_version_id, epsg, resolution_m, min_x, min_y, max_x, max_y, width, height, cells_inside)
  values (v_perimeter, 32617, 12.5, 0, 0, 1250, 1250, 100, 100, 10000) returning id into v_grid;
  insert into public.analysis_runs (grid_id, status, requested_by) values (v_grid, 'succeeded', u) returning id into v_run;
  insert into public.models (variables_run_id, grid_id, parameters, status, requested_by)
  values (v_run, v_grid, '{}', 'running', u) returning id into v_model;

  base := jsonb_build_object('bucket', 'geodata', 'size_bytes', 1, 'sha256', repeat('a', 64));
  clases := base || jsonb_build_object('kind', 'classes', 'object_path', 'models/sql4/c.tif', 'preview_path', 'models/sql4/c.png',
    'preview_bounds', jsonb_build_array(0, 0, 1, 1), 'scale', '{}'::jsonb, 'stats', '{"min": 1, "max": 5, "gvf": 0.9}'::jsonb,
    'breaks', jsonb_build_array(0.1, 0.2, 0.4, 0.6, 0.8, 0.9),
    'classes', jsonb_build_array(1, 2, 3, 4, 5));
  resultado := jsonb_build_object(
    'variables', jsonb_build_array(
      jsonb_build_object('code', 'elevacion', 'name', 'Elevación', 'unit', 'm', 'included', true, 'vif', 1.2,
        'reason', null, 'excluded_in_folds', 0),
      jsonb_build_object('code', 'ndbi', 'name', 'NDBI', 'unit', 'índice', 'included', false, 'vif', 9,
        'reason', 'collinear', 'excluded_in_folds', 5)),
    'metrics', jsonb_build_array(jsonb_build_object('scope', 'pooled', 'draw', 0, 'fold', null, 'auc', 0.6, 'brier', 0.25,
      'test_positives', 25, 'test_negatives', 25, 'train_positives', null, 'train_negatives', null, 'variables', jsonb_build_array())),
    'assets', jsonb_build_array(
      base || jsonb_build_object('kind', 'model', 'object_path', 'models/sql4/m.json'),
      base || jsonb_build_object('kind', 'dataset', 'object_path', 'models/sql4/d.csv'),
      base || jsonb_build_object('kind', 'contributions', 'object_path', 'models/sql4/x.tif')),
    'maps', jsonb_build_array(
      base || jsonb_build_object('kind', 'probability', 'object_path', 'models/sql4/p.tif', 'preview_path', 'models/sql4/p.png',
        'preview_bounds', jsonb_build_array(0, 0, 1, 1), 'scale', '{}'::jsonb, 'stats', '{"min": 0.1, "max": 0.9}'::jsonb),
      clases),
    'shap', jsonb_build_array(jsonb_build_object('code', 'elevacion', 'mean_abs', 0.5, 'mean', -0.1, 'share', 1,
      'dependence', jsonb_build_array())),
    'summary', '{"target": {"met": false}}'::jsonb);

  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{maps}', jsonb_build_array(resultado -> 'maps' -> 0)));
    raise exception 'FALLO: se cerró con explicación pero sin mapa de clases';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{shap,0,code}', '"ndbi"'));
    raise exception 'FALLO: se aceptó la explicación de una variable excluida';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{maps,1,breaks}', '[0.1, 0.4, 0.2, 0.6, 0.8, 0.9]'));
    raise exception 'FALLO: se aceptaron cortes desordenados';
  exception when check_violation then null;
  end;
  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{maps,1}', clases - 'breaks'));
    raise exception 'FALLO: se aceptó un mapa de clases sin cortes';
  exception when check_violation then null;
  end;
  begin
    perform public.complete_model(v_model, jsonb_set(resultado, '{maps,1,stats,max}', '6'));
    raise exception 'FALLO: se aceptó una sexta clase';
  exception when check_violation then null;
  end;
  if (select status from public.models where id = v_model) <> 'running'
     or exists (select 1 from public.maps where model_id = v_model) then
    raise exception 'FALLO: un cierre rechazado dejó restos';
  end if;

  perform public.complete_model(v_model, resultado);
  if (select array_length(breaks, 1) from public.maps where model_id = v_model and kind = 'classes') <> 6
     or (select count(*) from public.model_shap where model_id = v_model) <> 1
     or (select count(*) from public.model_assets where model_id = v_model) <> 3 then
    raise exception 'FALLO: el cierre no registró clases y explicación';
  end if;

  perform set_config('request.jwt.claims', jsonb_build_object('sub', u, 'role', 'authenticated')::text, true);
  set local role authenticated;
  if not exists (select 1 from public.model_shap where model_id = v_model) then
    raise exception 'FALLO: un rol de consulta debe ver la explicación';
  end if;
  begin
    delete from public.model_shap where model_id = v_model;
    raise exception 'FALLO: el navegador borró la explicación';
  exception when insufficient_privilege then null;
  end;
  reset role;
  if has_table_privilege('anon', 'public.model_shap', 'SELECT')
     or has_function_privilege('authenticated', 'public.complete_model(uuid, jsonb)', 'EXECUTE')
     or has_function_privilege('anon', 'public.complete_model(uuid, jsonb)', 'EXECUTE') then
    raise exception 'FALLO: permisos de más';
  end if;
  -- Una segunda relación convertiría la tabla en unión y rompería las consultas existentes.
  if (select count(*) from pg_constraint where conrelid = 'public.model_shap'::regclass and contype = 'f') <> 1 then
    raise exception 'FALLO: model_shap solo debe referenciar a models';
  end if;
end $$;

select 'OK: clases, cortes, explicación, cierre transaccional y permisos del módulo 4' as resultado;
rollback;
