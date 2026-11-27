-- Prueba de reglas de acceso y publicación. Todo ocurre dentro de una transacción que se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_acceso.sql
-- Si algo falla, la consulta termina con un error «FALLO: ...».
begin;

create temp table t_ids (k text primary key, v uuid) on commit drop;
grant select on t_ids to anon, authenticated, service_role;

do $$
declare
  u_analyst uuid := gen_random_uuid();
  u_admin uuid := gen_random_uuid();
  u_none uuid := gen_random_uuid();
  up jsonb; v_job uuid; v_version uuid; v_test uuid; v_grid uuid := gen_random_uuid();
  square text := '{"type":"Polygon","coordinates":[[[-79.66,0.95],[-79.64,0.95],[-79.64,0.97],[-79.66,0.97],[-79.66,0.95]]]}';
  sha text := repeat('a', 64);
  payload jsonb;
begin
  insert into auth.users (id, email) values
    (u_analyst, 'sql-analyst@geoflood.test'), (u_admin, 'sql-admin@geoflood.test'), (u_none, 'sql-none@geoflood.test');
  perform public.grant_role('sql-analyst@geoflood.test', 'analyst');
  perform public.grant_role('sql-admin@geoflood.test', 'data_admin');
  insert into t_ids values ('analyst', u_analyst), ('admin', u_admin), ('none', u_none);

  payload := jsonb_build_object('category', 'perimeter', 'layer_name', 'Prueba SQL perímetro',
    'source_name', 'Fuente SQL', 'source_date', '2026-01-01', 'license_terms', 'Uso de prueba',
    'filename', 'p.geojson', 'size_bytes', 100, 'is_test_material', false);

  begin
    perform public.create_upload(u_none, payload);
    raise exception 'FALLO: una cuenta sin rol pudo registrar una carga';
  exception when insufficient_privilege then null;
  end;

  up := public.create_upload(u_analyst, payload);
  v_version := (up ->> 'version_id')::uuid;
  v_job := public.request_job(u_analyst, v_version, 'ingest');
  begin
    perform public.request_job(u_analyst, v_version, 'ingest');
    raise exception 'FALLO: se aceptaron dos trabajos simultáneos';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  if public.claim_job(v_job) is null then raise exception 'FALLO: no se pudo tomar el trabajo'; end if;
  if public.claim_job(v_job) is not null then raise exception 'FALLO: el trabajo se tomó dos veces'; end if;
  perform public.add_features(v_job, jsonb_build_array(
    jsonb_build_object('index', 0, 'geometry', square, 'properties', '{"secreto":"x"}'::jsonb)));
  perform public.complete_ingest(v_job, jsonb_build_object(
    'crs_original', 'EPSG:4326', 'crs_processed', 'EPSG:32617', 'extent_wgs84', '[-79.66,0.95,-79.64,0.97]'::jsonb,
    'feature_count', 1, 'geometry_types', '["Polygon"]'::jsonb, 'coverage_pct', 100,
    'original', jsonb_build_object('kind', 'original', 'bucket', 'geodata', 'object_path', up ->> 'object_path',
      'size_bytes', 100, 'sha256', sha, 'content_type', 'application/geo+json'),
    'grid', jsonb_build_object('id', v_grid, 'epsg', 32617, 'resolution_m', 12.5,
      'min_x', 0, 'min_y', 0, 'max_x', 125, 'max_y', 125, 'width', 10, 'height', 10, 'cells_inside', 100),
    'assets', jsonb_build_array(jsonb_build_object('kind', 'processed_vector', 'bucket', 'geodata',
      'object_path', 'processed/sql/p.gpkg', 'size_bytes', 10, 'sha256', sha,
      'content_type', 'application/geopackage+sqlite3'))));
  if (select status from public.layer_versions where id = v_version) <> 'valid' then
    raise exception 'FALLO: la versión no quedó válida';
  end if;
  if (select count(*) from public.layer_assets
      where layer_version_id = v_version and derived_from is not null and grid_id = v_grid) <> 1 then
    raise exception 'FALLO: el derivado no quedó vinculado al original y a la cuadrícula';
  end if;

  begin
    perform public.publish_layer_version(u_analyst, v_version);
    raise exception 'FALLO: un analista pudo publicar';
  exception when insufficient_privilege then null;
  end;
  perform public.publish_layer_version(u_admin, v_version);

  -- Material de prueba: válido pero nunca publicable.
  up := public.create_upload(u_analyst,
    payload || jsonb_build_object('layer_name', 'Prueba SQL sintética', 'is_test_material', true));
  v_test := (up ->> 'version_id')::uuid;
  v_job := public.request_job(u_analyst, v_test, 'ingest');
  perform public.claim_job(v_job);
  perform public.add_features(v_job, jsonb_build_array(jsonb_build_object('index', 0, 'geometry', square)));
  perform public.complete_ingest(v_job, jsonb_build_object('feature_count', 1, 'is_test_material', false,
    'original', jsonb_build_object('kind', 'original', 'bucket', 'geodata', 'object_path', up ->> 'object_path',
      'size_bytes', 100, 'sha256', sha, 'content_type', 'application/geo+json')));
  begin
    perform public.publish_layer_version(u_admin, v_test);
    raise exception 'FALLO: se publicó material de prueba';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    update public.layer_versions set published_at = now() where id = v_test;
    raise exception 'FALLO: la restricción permitió publicar material de prueba';
  exception when check_violation then null;
  end;
  insert into t_ids values ('published', v_version), ('test', v_test);
end $$;

-- Visitante sin cuenta
set local role anon;
do $$
declare n integer;
begin
  select count(*) into n from public.published_layers() where version_id in (select v from t_ids);
  if n <> 1 then raise exception 'FALLO: el visor público debe ver solo la capa publicada (ve %)', n; end if;
  if json_array_length(public.published_layer_geojson((select v from t_ids where k = 'test')) -> 'features') <> 0 then
    raise exception 'FALLO: el visitante obtuvo geometrías no publicadas';
  end if;
  if (public.published_layer_geojson((select v from t_ids where k = 'published'))::jsonb -> 'features' -> 0 -> 'properties') ? 'secreto' then
    raise exception 'FALLO: el visor público expone atributos de origen';
  end if;
  begin
    perform 1 from public.layer_versions limit 1;
    raise exception 'FALLO: anon puede leer layer_versions';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.layer_version_geojson((select v from t_ids where k = 'test'));
    raise exception 'FALLO: anon puede usar la consulta técnica';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.create_upload((select v from t_ids where k = 'admin'), '{}'::jsonb);
    raise exception 'FALLO: anon puede ejecutar funciones del backend';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

-- Cuenta sin rol
select set_config('request.jwt.claims',
  json_build_object('sub', (select v from t_ids where k = 'none'), 'role', 'authenticated')::text, true);
set local role authenticated;
do $$
begin
  if (select count(*) from public.layer_versions) <> 0 or (select count(*) from public.layer_features) <> 0 then
    raise exception 'FALLO: una cuenta sin rol ve capas internas';
  end if;
  begin
    perform public.grant_role('sql-none@geoflood.test', 'admin');
    raise exception 'FALLO: una cuenta pudo asignarse un rol';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.user_roles (user_id, role_code) values ((select v from t_ids where k = 'none'), 'admin');
    raise exception 'FALLO: escritura directa en user_roles';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

-- Analista
select set_config('request.jwt.claims',
  json_build_object('sub', (select v from t_ids where k = 'analyst'), 'role', 'authenticated')::text, true);
set local role authenticated;
do $$
begin
  if (select count(*) from public.layer_versions where id in (select v from t_ids)) <> 2 then
    raise exception 'FALLO: el analista no ve las capas internas';
  end if;
  if not (public.my_access() -> 'permissions') ? 'layers.import' then
    raise exception 'FALLO: my_access no informa los permisos';
  end if;
  begin
    update public.layer_versions set status = 'valid';
    raise exception 'FALLO: el navegador puede modificar versiones';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.publish_layer_version((select v from t_ids where k = 'admin'), (select v from t_ids where k = 'test'));
    raise exception 'FALLO: el navegador puede suplantar a quien publica';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

select 'OK: reglas de acceso, publicación y trazabilidad verificadas' as resultado;
rollback;
