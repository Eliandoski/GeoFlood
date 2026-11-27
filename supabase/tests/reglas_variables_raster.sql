-- Entradas ráster en los cálculos. Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_variables_raster.sql
begin;

do $$
declare
  u uuid := gen_random_uuid(); v_source uuid; v_layer uuid; v_dem uuid := gen_random_uuid(); v_run uuid; ctx jsonb;
  v_version_dem uuid;
begin
  if exists (select 1 from public.analysis_runs where status in ('queued', 'running')) then
    raise exception 'FALLO: hay un cálculo en curso; repite la prueba cuando termine';
  end if;
  insert into auth.users (id, email) values (u, 'sql-raster@geoflood.test');
  perform public.grant_role('sql-raster@geoflood.test', 'analyst');
  insert into public.data_sources (name) values ('SQL ráster') returning id into v_source;
  insert into public.layers (category, data_type, name) values ('elevation', 'raster', 'SQL DEM') returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, status, upload_path,
    original_filename, declared_size_bytes, is_test_material, value_type)
  values (v_dem, v_layer, 'raster', 1, v_source, '2026-01-01', 'valid', 'uploads/sql/dem.tif', 'dem.tif', 1, true, 'continuous');
  insert into public.layer_assets (layer_version_id, kind, bucket, object_path, size_bytes, sha256, content_type)
  values (v_dem, 'original', 'geodata', 'uploads/sql/dem.tif', 1, repeat('c', 64), 'image/tiff');

  begin
    perform public.request_variables(u, jsonb_build_object('satellite_version_id', v_dem));
    raise exception 'FALLO: un DEM se aceptó como imagen satelital';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.request_variables(u, jsonb_build_object('elevation_version_id', v_dem, 'hydrology_resolution_m', 5));
    raise exception 'FALLO: se aceptó una resolución fuera de rango';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  v_run := public.request_variables(u, jsonb_build_object('elevation_version_id', v_dem));
  if (select (parameters ->> 'hydrology_resolution_m')::numeric from public.analysis_runs where id = v_run) <> 30 then
    raise exception 'FALLO: la resolución por defecto debe ser 30 m';
  end if;
  ctx := public.claim_run(v_run);
  if ctx -> 'inputs' -> 0 -> 'asset' ->> 'object_path' <> 'uploads/sql/dem.tif' then
    raise exception 'FALLO: un ráster debe leerse de su archivo original';
  end if;
  if has_function_privilege('authenticated', 'public.request_variables(uuid, jsonb, integer)', 'EXECUTE')
     or has_function_privilege('anon', 'public.claim_run(uuid)', 'EXECUTE') then
    raise exception 'FALLO: las funciones reemplazadas perdieron sus restricciones';
  end if;
end $$;

select 'OK: entradas ráster, parámetros y permisos verificados' as resultado;
rollback;
