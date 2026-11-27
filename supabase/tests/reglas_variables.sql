-- Reglas del módulo 2 (variables). Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_variables.sql
begin;

create temp table t_ids (k text primary key, v uuid) on commit drop;
grant select on t_ids to anon, authenticated;

do $$
declare
  u_analyst uuid := gen_random_uuid(); u_reader uuid := gen_random_uuid(); u_none uuid := gen_random_uuid();
  v_source uuid; v_layer uuid; v_perimeter uuid := gen_random_uuid(); v_roads uuid := gen_random_uuid();
  v_run uuid; ctx jsonb; sha text := repeat('b', 64);
begin
  insert into auth.users (id, email) values
    (u_analyst, 'sql-var-analyst@geoflood.test'), (u_reader, 'sql-var-reader@geoflood.test'), (u_none, 'sql-var-none@geoflood.test');
  perform public.grant_role('sql-var-analyst@geoflood.test', 'analyst');
  perform public.grant_role('sql-var-reader@geoflood.test', 'planner');
  insert into t_ids values ('analyst', u_analyst), ('reader', u_reader), ('none', u_none);

  insert into public.data_sources (name) values ('SQL variables') returning id into v_source;
  insert into public.layers (category, data_type, name) values ('perimeter', 'vector', 'SQL variables perímetro') returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, status, upload_path,
    original_filename, declared_size_bytes, is_test_material)
  values (v_perimeter, v_layer, 'vector', 1, v_source, '2026-01-01', 'valid', 'uploads/sql/var-p.geojson', 'p.geojson', 1, true);
  insert into public.layer_features (layer_version_id, feature_index, geom) values (v_perimeter, 0,
    extensions.st_geomfromtext('POLYGON((-79.66 0.95,-79.64 0.95,-79.64 0.97,-79.66 0.97,-79.66 0.95))', 4326));
  insert into public.grids (perimeter_version_id, epsg, resolution_m, min_x, min_y, max_x, max_y, width, height, cells_inside)
  values (v_perimeter, 32617, 12.5, 0, 0, 125, 125, 10, 10, 100);

  insert into public.layers (category, data_type, name) values ('road_network', 'vector', 'SQL variables vías') returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, status, upload_path,
    original_filename, declared_size_bytes, is_test_material)
  values (v_roads, v_layer, 'vector', 1, v_source, '2026-01-01', 'valid', 'uploads/sql/var-r.geojson', 'r.geojson', 1, true);

  begin
    perform public.request_variables(u_reader, jsonb_build_object('road_network_version_id', v_roads));
    raise exception 'FALLO: una cuenta de consulta pudo pedir un cálculo';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.request_variables(u_analyst, jsonb_build_object('waterways_version_id', v_roads));
    raise exception 'FALLO: se aceptó una capa de otro tipo';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.request_variables(u_analyst, '{}'::jsonb);
    raise exception 'FALLO: se aceptó un cálculo sin entradas';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;

  v_run := public.request_variables(u_analyst, jsonb_build_object('road_network_version_id', v_roads, 'density_radius_m', 300));
  begin
    perform public.request_variables(u_analyst, jsonb_build_object('road_network_version_id', v_roads));
    raise exception 'FALLO: se aceptaron dos cálculos simultáneos';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  if not (select is_test_material from public.analysis_runs where id = v_run) then
    raise exception 'FALLO: un cálculo con entradas de prueba debe quedar marcado';
  end if;
  if public.claim_job(v_run) is not null then raise exception 'FALLO: un cálculo se tomó como importación'; end if;
  ctx := public.claim_run(v_run);
  if ctx is null or ctx -> 'grid' ->> 'id' is null or jsonb_array_length(ctx -> 'inputs') <> 1 then
    raise exception 'FALLO: contexto del cálculo incompleto';
  end if;
  if public.claim_run(v_run) is not null then raise exception 'FALLO: el cálculo se tomó dos veces'; end if;
  perform public.complete_run(v_run, jsonb_build_object('variables', jsonb_build_array(jsonb_build_object(
    'code', 'dist_vias', 'name', 'Distancia a vías', 'unit', 'm', 'bucket', 'geodata', 'object_path', 'runs/sql/d.tif',
    'size_bytes', 10, 'sha256', sha, 'preview_path', 'runs/sql/d.png', 'preview_bounds', '[-79.66,0.95,-79.64,0.97]'::jsonb,
    'scale', '{}'::jsonb, 'stats', '{}'::jsonb))));
  perform public.fail_run(v_run, 'x', 'no debe cambiar un cálculo terminado');
  if (select status from public.analysis_runs where id = v_run) <> 'succeeded' then
    raise exception 'FALLO: el cálculo terminado cambió de estado';
  end if;
  insert into t_ids values ('run', v_run);
end $$;

set local role anon;
do $$
begin
  begin
    perform 1 from public.analysis_runs limit 1;
    raise exception 'FALLO: un visitante lee los cálculos';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

select set_config('request.jwt.claims', json_build_object('sub', (select v from t_ids where k = 'none'), 'role', 'authenticated')::text, true);
set local role authenticated;
do $$
begin
  if (select count(*) from public.analysis_runs) <> 0 or (select count(*) from public.run_variables) <> 0 then
    raise exception 'FALLO: una cuenta sin rol ve cálculos';
  end if;
end $$;
reset role;

select set_config('request.jwt.claims', json_build_object('sub', (select v from t_ids where k = 'reader'), 'role', 'authenticated')::text, true);
set local role authenticated;
do $$
begin
  if (select count(*) from public.run_variables where run_id = (select v from t_ids where k = 'run')) <> 1 then
    raise exception 'FALLO: la consulta técnica no ve las variables';
  end if;
  begin
    update public.analysis_runs set status = 'queued';
    raise exception 'FALLO: el navegador puede modificar cálculos';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.request_variables((select v from t_ids where k = 'analyst'), '{}'::jsonb);
    raise exception 'FALLO: el navegador puede ejecutar funciones del backend';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

select 'OK: permisos, entradas y estados de los cálculos verificados' as resultado;
rollback;
