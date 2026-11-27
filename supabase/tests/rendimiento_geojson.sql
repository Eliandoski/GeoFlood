-- Comprueba que una capa densa se pueda leer por páginas dentro de los límites de tiempo.
-- Todo se revierte:  npx supabase db query --linked -f supabase/tests/rendimiento_geojson.sql
begin;

create temp table t_bench (k text primary key, v text) on commit drop;
grant select, insert on t_bench to anon, authenticated;

do $$
declare
  v_source uuid; v_layer uuid; v_version uuid := gen_random_uuid(); v_user uuid := gen_random_uuid();
begin
  insert into auth.users (id, email) values (v_user, 'sql-rendimiento@geoflood.test');
  perform public.grant_role('sql-rendimiento@geoflood.test', 'analyst');
  insert into public.data_sources (name) values ('Rendimiento SQL') returning id into v_source;
  insert into public.layers (category, data_type, name)
  values ('road_network', 'vector', 'Rendimiento SQL') returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, license_terms,
    status, upload_path, original_filename, declared_size_bytes, published_at)
  values (v_version, v_layer, 'vector', 1, v_source, '2026-01-01', 'Uso de prueba', 'valid',
    'uploads/sql/rendimiento.geojson', 'rendimiento.geojson', 1, now());
  -- 20 000 líneas de 24 vértices.
  insert into public.layer_features (layer_version_id, feature_index, geom, properties)
  select v_version, i, extensions.st_setsrid(extensions.st_makeline(array(
      select extensions.st_makepoint(-79.668 + (i % 120) * 0.0003 + k * 0.00001,
                                     0.946 + (i / 120) * 0.0002 + (k % 3) * 0.00002)
      from generate_series(0, 23) k)), 4326), jsonb_build_object('tramo', i, 'nombre', 'Calle de prueba')
  from generate_series(0, 19999) i;
  insert into t_bench values ('version', v_version::text), ('user', v_user::text);
end $$;
analyze public.layer_features;

set local role anon;
do $$
declare
  v uuid := (select t.v from t_bench t where k = 'version');
  cursor_index integer := -1; page json; total integer := 0; started timestamptz; worst numeric := 0;
begin
  loop
    started := clock_timestamp();
    page := public.published_layer_geojson(v, cursor_index);
    worst := greatest(worst, extract(epoch from clock_timestamp() - started));
    total := total + json_array_length(page -> 'features');
    exit when page ->> 'next' is null;
    cursor_index := (page ->> 'next')::integer;
  end loop;
  if total <> 20000 then raise exception 'FALLO: el visor público recibió % de 20000 entidades', total; end if;
  if worst > 1.5 then raise exception 'FALLO: una página pública tardó % s', round(worst, 2); end if;
  insert into t_bench values ('pagina_publica_max_s', round(worst, 3)::text);
end $$;
reset role;

select set_config('request.jwt.claims',
  json_build_object('sub', (select v from t_bench where k = 'user'), 'role', 'authenticated')::text, true);
set local role authenticated;
do $$
declare
  v uuid := (select t.v from t_bench t where k = 'version');
  cursor_index integer := -1; page json; total integer := 0; started timestamptz; worst numeric := 0;
begin
  loop
    started := clock_timestamp();
    page := public.layer_version_geojson(v, cursor_index);
    worst := greatest(worst, extract(epoch from clock_timestamp() - started));
    total := total + json_array_length(page -> 'features');
    exit when page ->> 'next' is null;
    cursor_index := (page ->> 'next')::integer;
  end loop;
  if total <> 20000 then raise exception 'FALLO: el panel recibió % de 20000 entidades', total; end if;
  if worst > 4 then raise exception 'FALLO: una página técnica tardó % s', round(worst, 2); end if;
  insert into t_bench values ('pagina_tecnica_max_s', round(worst, 3)::text);
end $$;
reset role;

select k as medida, v as segundos from t_bench where k like 'pagina%' order by k;
rollback;
