-- GeoFlood-AI · Módulo 3: modelos de susceptibilidad (RF-006 a RF-008, RNF-CAL-007).
--
-- Modelo: Cálculo de variables 1:N Modelo · Modelo N:M Versión de capa (entradas)
--         Modelo 1:N Variable (VIF) · Modelo 1:N Métrica · Modelo 1:N Archivo · Modelo 1:N Mapa
-- Igual que antes, el navegador solo lee y toda escritura pasa por funciones del backend.

-- ---------------------------------------------------------------------------
-- Nueva categoría de capa: máscara de agua
-- ---------------------------------------------------------------------------
do $$
declare
  c record;
begin
  for c in select conname from pg_constraint
    where conrelid = 'public.layers'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%category%'
  loop
    execute format('alter table public.layers drop constraint %I', c.conname);
  end loop;
end $$;

alter table public.layers add constraint layers_category_check check (category in
  ('perimeter', 'flood_inventory', 'waterways', 'road_network', 'elevation', 'satellite', 'precipitation', 'water_mask'));
alter table public.layers add constraint layers_category_type_check check (
  data_type = case when category in ('elevation', 'satellite', 'precipitation', 'water_mask') then 'raster' else 'vector' end);

create or replace function public.create_upload(p_actor uuid, p jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_category text := p ->> 'category';
  v_type text := case when p ->> 'category' in ('elevation', 'satellite', 'precipitation', 'water_mask')
    then 'raster' else 'vector' end;
  v_source uuid;
  v_layer uuid;
  v_id uuid := gen_random_uuid();
  v_number integer;
  v_path text;
begin
  perform private.require_permission(p_actor, 'layers.import');

  insert into public.data_sources as s (name, organization)
  values (trim(p ->> 'source_name'), trim(coalesce(p ->> 'source_organization', '')))
  on conflict (lower(name), lower(organization)) do update set name = s.name
  returning s.id into v_source;

  insert into public.layers as l (category, data_type, name)
  values (v_category, v_type, trim(p ->> 'layer_name'))
  on conflict (category, lower(name)) do update set name = l.name
  returning l.id into v_layer;

  perform pg_advisory_xact_lock(hashtextextended(v_layer::text, 0));
  select coalesce(max(version_number), 0) + 1 into v_number from public.layer_versions where layer_id = v_layer;
  v_path := format('uploads/%s/%s/%s', p_actor, v_id, p ->> 'filename');

  insert into public.layer_versions (
    id, layer_id, data_type, version_number, source_id, source_url, source_date, license_terms, notes,
    is_test_material, value_type, upload_path, original_filename, declared_size_bytes, created_by)
  values (
    v_id, v_layer, v_type, v_number, v_source, nullif(trim(p ->> 'source_url'), ''), (p ->> 'source_date')::date,
    trim(coalesce(p ->> 'license_terms', '')), trim(coalesce(p ->> 'notes', '')),
    coalesce((p ->> 'is_test_material')::boolean, false),
    case when v_type = 'raster' then coalesce(p ->> 'value_type', 'continuous') end,
    v_path, p ->> 'filename', (p ->> 'size_bytes')::bigint, p_actor);

  perform private.audit(p_actor, 'layer_version.created', 'layer_version', v_id::text,
    jsonb_build_object('category', v_category, 'version', v_number));

  return jsonb_build_object('version_id', v_id, 'version_number', v_number, 'object_path', v_path);
end $$;

-- ---------------------------------------------------------------------------
-- Tablas
-- ---------------------------------------------------------------------------
create table public.models (
  id uuid primary key default gen_random_uuid(),
  -- Un cálculo usado por un modelo no se puede borrar: se perdería la trazabilidad.
  variables_run_id uuid not null references public.analysis_runs (id) on delete restrict,
  grid_id uuid not null references public.grids (id) on delete restrict,
  parameters jsonb not null,
  status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  is_test_material boolean not null default false,
  requested_by uuid not null,
  error_code text,
  error_message text,
  warnings jsonb not null default '[]'::jsonb,
  summary jsonb not null default '{}'::jsonb,
  processing_info jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index models_created_idx on public.models (created_at desc);
create index models_run_idx on public.models (variables_run_id);
create unique index models_one_active_idx on public.models ((true)) where status in ('queued', 'running');

create table public.model_inputs (
  model_id uuid not null references public.models (id) on delete cascade,
  layer_version_id uuid not null references public.layer_versions (id) on delete restrict,
  role text not null check (role in ('flood_inventory', 'waterways', 'water_mask')),
  primary key (model_id, role)
);
create index model_inputs_version_idx on public.model_inputs (layer_version_id);

-- RF-006: cada variable candidata, su VIF y si se excluyó.
create table public.model_variables (
  model_id uuid not null references public.models (id) on delete cascade,
  code text not null,
  name text not null,
  unit text not null,
  included boolean not null,
  vif double precision,
  reason text check (reason in ('collinear', 'constant')),
  excluded_in_folds integer not null default 0 check (excluded_in_folds >= 0),
  primary key (model_id, code)
);

-- RF-007: métricas por partición y agrupadas, en cada repetición del muestreo.
create table public.model_metrics (
  id bigint generated always as identity primary key,
  model_id uuid not null references public.models (id) on delete cascade,
  scope text not null check (scope in ('fold', 'pooled')),
  draw integer not null check (draw >= 0),
  fold integer check (fold between 0 and 4),
  auc double precision not null check (auc between 0 and 1),
  brier double precision not null check (brier between 0 and 1),
  test_positives integer not null,
  test_negatives integer not null,
  train_positives integer,
  train_negatives integer,
  variables text[] not null default '{}',
  check ((scope = 'fold') = (fold is not null))
);
create index model_metrics_model_idx on public.model_metrics (model_id);

create table public.model_assets (
  id uuid primary key default gen_random_uuid(),
  model_id uuid not null references public.models (id) on delete cascade,
  kind text not null check (kind in ('model', 'dataset')),
  bucket text not null,
  object_path text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  unique (model_id, kind),
  unique (bucket, object_path)
);

-- RF-008: mapas generados por un modelo. El módulo 4 añadirá el clasificado.
create table public.maps (
  id uuid primary key default gen_random_uuid(),
  model_id uuid not null references public.models (id) on delete cascade,
  kind text not null check (kind in ('probability')),
  bucket text not null,
  object_path text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  preview_path text not null,
  preview_bounds double precision[] not null check (array_length(preview_bounds, 1) = 4),
  scale jsonb not null,
  stats jsonb not null check ((stats ->> 'min')::numeric >= 0 and (stats ->> 'max')::numeric <= 1),
  created_at timestamptz not null default now(),
  unique (model_id, kind),
  unique (bucket, object_path)
);

-- ---------------------------------------------------------------------------
-- Funciones del backend
-- ---------------------------------------------------------------------------
create function public.request_model(p_actor uuid, p jsonb, p_stale_minutes integer default 30)
returns uuid language plpgsql security definer set search_path = '' as $$
declare
  v_run public.analysis_runs;
  v_grid jsonb;
  v_version public.layer_versions;
  v_category text;
  v_role text;
  v_model uuid;
  v_test boolean;
  v_parameters jsonb;
begin
  perform private.require_permission(p_actor, 'layers.process');

  v_parameters := jsonb_build_object(
    'vif_threshold', coalesce((p ->> 'vif_threshold')::numeric, 5),
    'block_size_m', coalesce((p ->> 'block_size_m')::integer, 1000),
    'buffer_m', coalesce((p ->> 'buffer_m')::integer, 250),
    'exclusion_m', coalesce((p ->> 'exclusion_m')::integer, 200),
    'negative_ratio', coalesce((p ->> 'negative_ratio')::integer, 1),
    'repetitions', coalesce((p ->> 'repetitions')::integer, 10),
    'seed', coalesce((p ->> 'seed')::integer, 42));
  if (v_parameters ->> 'vif_threshold')::numeric not between 2 and 50
     or (v_parameters ->> 'block_size_m')::integer not between 500 and 3000
     or (v_parameters ->> 'buffer_m')::integer not between 0 and 1000
     or (v_parameters ->> 'exclusion_m')::integer not between 50 and 1000
     or (v_parameters ->> 'negative_ratio')::integer not between 1 and 5
     or (v_parameters ->> 'repetitions')::integer not between 1 and 20
     or (v_parameters ->> 'seed')::integer < 0 then
    raise exception 'conflict: hay un parámetro fuera de rango' using errcode = 'P0001';
  end if;

  update public.models set status = 'failed', error_code = 'timeout',
    error_message = 'El entrenamiento no terminó dentro del tiempo permitido.', finished_at = now()
  where status in ('queued', 'running')
    and coalesce(started_at, created_at) <= now() - make_interval(mins => p_stale_minutes);
  if exists (select 1 from public.models where status in ('queued', 'running')) then
    raise exception 'conflict: ya hay un entrenamiento en curso' using errcode = 'P0001';
  end if;

  select * into v_run from public.analysis_runs where id = (p ->> 'variables_run_id')::uuid;
  if not found then
    raise exception 'not_found: el cálculo de variables no existe' using errcode = 'P0002';
  end if;
  if v_run.status <> 'succeeded' or (select count(*) from public.run_variables where run_id = v_run.id) < 2 then
    raise exception 'conflict: elige un cálculo terminado con al menos dos variables' using errcode = 'P0001';
  end if;
  v_grid := public.reference_grid();
  if v_grid is null or (v_grid ->> 'id')::uuid <> v_run.grid_id then
    raise exception 'conflict: el cálculo usa una cuadrícula anterior; vuelve a calcular las variables'
      using errcode = 'P0001';
  end if;
  if coalesce(p ->> 'flood_inventory_version_id', '') = '' then
    raise exception 'conflict: elige el inventario de inundaciones' using errcode = 'P0001';
  end if;

  v_test := v_run.is_test_material;
  insert into public.models (variables_run_id, grid_id, parameters, is_test_material, requested_by)
  values (v_run.id, v_run.grid_id, v_parameters, v_test, p_actor)
  returning id into v_model;

  foreach v_role in array array['flood_inventory', 'waterways', 'water_mask'] loop
    continue when coalesce(p ->> (v_role || '_version_id'), '') = '';
    select * into v_version from public.layer_versions where id = (p ->> (v_role || '_version_id'))::uuid;
    if not found then
      raise exception 'not_found: la capa de entrada no existe' using errcode = 'P0002';
    end if;
    select category into v_category from public.layers where id = v_version.layer_id;
    if v_version.status <> 'valid' or v_category <> v_role then
      raise exception 'conflict: la entrada debe ser una capa válida del tipo correcto' using errcode = 'P0001';
    end if;
    insert into public.model_inputs (model_id, layer_version_id, role) values (v_model, v_version.id, v_role);
    v_test := v_test or v_version.is_test_material;
  end loop;
  update public.models set is_test_material = v_test where id = v_model;

  perform private.audit(p_actor, 'model.requested', 'model', v_model::text, v_parameters);
  return v_model;
end $$;

create function public.claim_model(p_model uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  m public.models;
begin
  update public.models set status = 'running', started_at = now()
  where id = p_model and status = 'queued' returning * into m;
  if not found then
    return null;
  end if;
  return jsonb_build_object(
    'model', to_jsonb(m),
    'grid', (
      select to_jsonb(g) || jsonb_build_object(
        'is_test_material', v.is_test_material,
        'perimeter', (select extensions.st_asgeojson(extensions.st_union(f.geom), 9)::jsonb
                      from public.layer_features f where f.layer_version_id = v.id))
      from public.grids g join public.layer_versions v on v.id = g.perimeter_version_id
      where g.id = m.grid_id),
    'variables', (
      select jsonb_agg(jsonb_build_object('code', r.code, 'name', r.name, 'unit', r.unit, 'bucket', r.bucket,
        'object_path', r.object_path, 'sha256', r.sha256)
        order by array_position(array['elevacion', 'pendiente', 'twi', 'spi', 'ndvi', 'ndbi', 'dist_cauces',
          'dens_drenaje', 'dist_vias', 'dens_vial'], r.code), r.code)
      from public.run_variables r where r.run_id = m.variables_run_id),
    'inputs', (
      select jsonb_agg(jsonb_build_object('role', i.role, 'version_id', i.layer_version_id,
        'asset', (select jsonb_build_object('bucket', a.bucket, 'object_path', a.object_path, 'sha256', a.sha256)
                  from public.layer_assets a
                  where a.layer_version_id = i.layer_version_id
                    and a.kind = case when i.role = 'water_mask' then 'original' else 'processed_vector' end
                  order by a.created_at desc limit 1)) order by i.role)
      from public.model_inputs i where i.model_id = m.id));
end $$;

-- Cierre transaccional: el modelo solo termina si quedan variables, métricas, archivos y mapa.
create function public.complete_model(p_model uuid, r jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare
  m public.models;
begin
  select * into m from public.models where id = p_model for update;
  if not found or m.status <> 'running' then
    raise exception 'conflict: el entrenamiento no está en ejecución' using errcode = 'P0001';
  end if;
  if jsonb_array_length(coalesce(r -> 'variables', '[]'::jsonb)) = 0
     or jsonb_array_length(coalesce(r -> 'metrics', '[]'::jsonb)) = 0
     or jsonb_array_length(coalesce(r -> 'assets', '[]'::jsonb)) < 2
     or jsonb_array_length(coalesce(r -> 'maps', '[]'::jsonb)) = 0 then
    raise exception 'conflict: el entrenamiento está incompleto' using errcode = 'P0001';
  end if;

  insert into public.model_variables (model_id, code, name, unit, included, vif, reason, excluded_in_folds)
  select p_model, x ->> 'code', x ->> 'name', x ->> 'unit', (x ->> 'included')::boolean,
         (x ->> 'vif')::double precision, x ->> 'reason', (x ->> 'excluded_in_folds')::integer
  from jsonb_array_elements(r -> 'variables') as x;

  insert into public.model_metrics (model_id, scope, draw, fold, auc, brier, test_positives, test_negatives,
    train_positives, train_negatives, variables)
  select p_model, x ->> 'scope', (x ->> 'draw')::integer, (x ->> 'fold')::integer,
         (x ->> 'auc')::double precision, (x ->> 'brier')::double precision,
         (x ->> 'test_positives')::integer, (x ->> 'test_negatives')::integer,
         (x ->> 'train_positives')::integer, (x ->> 'train_negatives')::integer,
         coalesce((select array_agg(value) from jsonb_array_elements_text(x -> 'variables')), '{}')
  from jsonb_array_elements(r -> 'metrics') as x;

  insert into public.model_assets (model_id, kind, bucket, object_path, size_bytes, sha256)
  select p_model, x ->> 'kind', x ->> 'bucket', x ->> 'object_path', (x ->> 'size_bytes')::bigint, x ->> 'sha256'
  from jsonb_array_elements(r -> 'assets') as x;

  insert into public.maps (model_id, kind, bucket, object_path, size_bytes, sha256, preview_path, preview_bounds,
    scale, stats)
  select p_model, x ->> 'kind', x ->> 'bucket', x ->> 'object_path', (x ->> 'size_bytes')::bigint, x ->> 'sha256',
         x ->> 'preview_path', private.number_array(x -> 'preview_bounds'), x -> 'scale', x -> 'stats'
  from jsonb_array_elements(r -> 'maps') as x;

  update public.models set status = 'succeeded', finished_at = now(),
    summary = coalesce(r -> 'summary', '{}'::jsonb),
    warnings = coalesce(r -> 'warnings', '[]'::jsonb),
    processing_info = coalesce(r -> 'processing_info', '{}'::jsonb)
  where id = p_model;
  perform private.audit(m.requested_by, 'model.trained', 'model', p_model::text,
    jsonb_build_object('target_met', r -> 'summary' -> 'target' -> 'met'));
end $$;

create function public.fail_model(p_model uuid, p_code text, p_message text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_actor uuid;
begin
  update public.models set status = 'failed', error_code = p_code, error_message = p_message, finished_at = now()
  where id = p_model and status in ('queued', 'running')
  returning requested_by into v_actor;
  if found then
    perform private.audit(v_actor, 'model.failed', 'model', p_model::text, jsonb_build_object('code', p_code));
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- RLS y permisos
-- ---------------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array['models', 'model_inputs', 'model_variables', 'model_metrics', 'model_assets', 'maps'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated, service_role', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('grant select, insert, update, delete on public.%I to service_role', t);
    execute format('create policy %I on public.%I for select to authenticated using ((select private.has_permission(%L)))',
      t || '_read', t, 'layers.read');
  end loop;
end $$;

do $$
declare
  f text;
begin
  foreach f in array array['request_model(uuid, jsonb, integer)', 'claim_model(uuid)', 'complete_model(uuid, jsonb)',
    'fail_model(uuid, text, text)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;
