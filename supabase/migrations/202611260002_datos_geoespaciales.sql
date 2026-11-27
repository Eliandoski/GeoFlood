-- GeoFlood-AI · Gestión de datos geoespaciales (módulo 1).
-- Cubre RF-001 a RF-004, RNF-BDD-001 a 003, RNF-OTR-004 y las reglas de publicación.
--
-- Modelo: Fuente 1:N Versión · Capa 1:N Versión · Versión 1:N Archivo (Storage)
--         Versión 1:N Entidad (PostGIS) · Versión de perímetro 1:1 Cuadrícula · Versión 1:N Trabajo
--
-- Los clientes web solo leen. Toda escritura pasa por funciones que ejecuta el backend
-- (service_role) y que vuelven a comprobar el permiso de la persona que la pidió.

create table public.data_sources (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(trim(name)) between 2 and 200),
  organization text not null default '' check (length(organization) <= 200),
  created_at timestamptz not null default now()
);
create unique index data_sources_identity_idx on public.data_sources (lower(name), lower(organization));

create table public.layers (
  id uuid primary key default gen_random_uuid(),
  category text not null check (category in
    ('perimeter', 'flood_inventory', 'waterways', 'road_network', 'elevation', 'satellite', 'precipitation')),
  data_type text not null check (data_type in ('vector', 'raster')),
  name text not null check (length(trim(name)) between 3 and 160),
  created_at timestamptz not null default now(),
  check (data_type = case when category in ('elevation', 'satellite', 'precipitation') then 'raster' else 'vector' end),
  unique (id, data_type)
);
create unique index layers_identity_idx on public.layers (category, lower(name));

create table public.layer_versions (
  id uuid primary key default gen_random_uuid(),
  layer_id uuid not null,
  data_type text not null,
  version_number integer not null check (version_number > 0),
  source_id uuid not null references public.data_sources (id),
  source_url text,
  source_date date not null,
  license_terms text not null default '',
  notes text not null default '',
  is_test_material boolean not null default false,
  value_type text check (value_type in ('continuous', 'categorical')),

  status text not null default 'awaiting_upload'
    check (status in ('awaiting_upload', 'queued', 'processing', 'valid', 'invalid', 'failed')),
  upload_path text not null unique,
  original_filename text not null,
  declared_size_bytes bigint not null check (declared_size_bytes > 0),

  -- Metadatos obtenidos del archivo
  crs_original text,
  crs_processed text,
  extent_wgs84 double precision[] check (extent_wgs84 is null or array_length(extent_wgs84, 1) = 4),
  footprint extensions.geometry(Polygon, 4326),
  feature_count integer,
  geometry_types text[],
  perimeter_coverage_pct numeric(6, 2) check (perimeter_coverage_pct between 0 and 100),
  raster_metadata jsonb,
  validation_errors jsonb not null default '[]'::jsonb,
  validation_warnings jsonb not null default '[]'::jsonb,
  processing_info jsonb not null default '{}'::jsonb,

  normalization_status text not null default 'not_started'
    check (normalization_status in ('not_started', 'pending_grid', 'queued', 'processing', 'done', 'failed')),
  normalization_error text,
  grid_id uuid,

  published_at timestamptz,
  published_by uuid,
  created_by uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),

  foreign key (layer_id, data_type) references public.layers (id, data_type),
  unique (layer_id, version_number),
  -- Solo se publican capas vectoriales válidas. El material de prueba nunca llega al visor público.
  constraint publication_rules check (
    published_at is null or (status = 'valid' and not is_test_material and data_type = 'vector'))
);
create index layer_versions_layer_idx on public.layer_versions (layer_id);
create index layer_versions_created_idx on public.layer_versions (created_at desc);
create index layer_versions_footprint_idx on public.layer_versions using gist (footprint);
create unique index layer_versions_one_published_idx on public.layer_versions (layer_id) where published_at is not null;

-- Cuadrícula común de 12,5 m derivada de una versión válida del perímetro.
create table public.grids (
  id uuid primary key default gen_random_uuid(),
  perimeter_version_id uuid not null unique references public.layer_versions (id) on delete cascade,
  epsg integer not null,
  resolution_m numeric(8, 3) not null check (resolution_m > 0),
  -- PostgreSQL reserva «xmin»: los límites se llaman min_x, min_y, max_x, max_y.
  min_x double precision not null,
  min_y double precision not null,
  max_x double precision not null,
  max_y double precision not null,
  width integer not null check (width > 0),
  height integer not null check (height > 0),
  cells_inside integer not null check (cells_inside > 0 and cells_inside <= width::bigint * height),
  created_at timestamptz not null default now()
);

alter table public.layer_versions
  add constraint layer_versions_grid_fk foreign key (grid_id) references public.grids (id) on delete set null;

-- Cada objeto de Storage tiene su registro: originales y derivados.
create table public.layer_assets (
  id uuid primary key default gen_random_uuid(),
  layer_version_id uuid not null references public.layer_versions (id) on delete cascade,
  kind text not null check (kind in ('original', 'processed_vector', 'normalized_raster', 'grid_mask')),
  bucket text not null,
  object_path text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  content_type text not null,
  derived_from uuid references public.layer_assets (id) on delete cascade,
  grid_id uuid references public.grids (id) on delete set null,
  processing jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (bucket, object_path),
  check (kind = 'original' or derived_from is not null)
);
create index layer_assets_version_idx on public.layer_assets (layer_version_id);

create table public.layer_features (
  id bigint generated always as identity primary key,
  layer_version_id uuid not null references public.layer_versions (id) on delete cascade,
  feature_index integer not null,
  geom extensions.geometry(Geometry, 4326) not null check (extensions.st_isvalid(geom)),
  properties jsonb not null default '{}'::jsonb,
  unique (layer_version_id, feature_index)
);
create index layer_features_geom_idx on public.layer_features using gist (geom);

create table public.import_jobs (
  id uuid primary key default gen_random_uuid(),
  layer_version_id uuid not null references public.layer_versions (id) on delete cascade,
  kind text not null check (kind in ('ingest', 'normalize')),
  status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  requested_by uuid not null,
  execution_ref text,
  error_code text,
  error_message text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index import_jobs_version_idx on public.import_jobs (layer_version_id, created_at desc);
create unique index import_jobs_one_active_idx on public.import_jobs (layer_version_id)
  where status in ('queued', 'running');

create function private.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;
create trigger layer_versions_touch before update on public.layer_versions
  for each row execute function private.touch_updated_at();

-- ---------------------------------------------------------------------------
-- Registro de la carga (RF-004)
-- ---------------------------------------------------------------------------
create function public.create_upload(p_actor uuid, p jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_category text := p ->> 'category';
  v_type text := case when p ->> 'category' in ('elevation', 'satellite', 'precipitation') then 'raster' else 'vector' end;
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
-- Trabajos de procesamiento
-- ---------------------------------------------------------------------------
create function public.request_job(p_actor uuid, p_version uuid, p_kind text, p_stale_minutes integer default 30)
returns uuid language plpgsql security definer set search_path = '' as $$
declare
  v public.layer_versions;
  v_active public.import_jobs;
  v_job uuid;
begin
  perform private.require_permission(p_actor, 'layers.process');

  select * into v from public.layer_versions where id = p_version for update;
  if not found then
    raise exception 'not_found: la versión no existe' using errcode = 'P0002';
  end if;

  select * into v_active from public.import_jobs
  where layer_version_id = p_version and status in ('queued', 'running');
  if found then
    if coalesce(v_active.started_at, v_active.created_at) > now() - make_interval(mins => p_stale_minutes) then
      raise exception 'conflict: ya hay un trabajo en curso para esta versión' using errcode = 'P0001';
    end if;
    update public.import_jobs set status = 'failed', error_code = 'timeout',
      error_message = 'El trabajo no terminó dentro del tiempo permitido.', finished_at = now()
    where id = v_active.id;
    if v_active.kind = 'ingest' then
      delete from public.layer_features where layer_version_id = p_version;
      update public.layer_versions set status = 'failed' where id = p_version;
      v.status := 'failed';
    else
      update public.layer_versions set normalization_status = 'failed' where id = p_version;
    end if;
  end if;

  if p_kind = 'ingest' then
    if v.status not in ('awaiting_upload', 'failed') then
      raise exception 'conflict: la versión en estado % no admite una nueva importación', v.status using errcode = 'P0001';
    end if;
    update public.layer_versions
    set status = 'queued', validation_errors = '[]'::jsonb, validation_warnings = '[]'::jsonb
    where id = p_version;
  elsif p_kind = 'normalize' then
    if v.status <> 'valid' or v.data_type <> 'raster' then
      raise exception 'conflict: solo se normalizan capas ráster válidas' using errcode = 'P0001';
    end if;
    update public.layer_versions set normalization_status = 'queued', normalization_error = null where id = p_version;
  else
    raise exception 'conflict: tipo de trabajo desconocido' using errcode = 'P0001';
  end if;

  insert into public.import_jobs (layer_version_id, kind, requested_by)
  values (p_version, p_kind, p_actor) returning id into v_job;

  perform private.audit(p_actor, 'job.requested', 'layer_version', p_version::text,
    jsonb_build_object('job_id', v_job, 'kind', p_kind));
  return v_job;
end $$;

create function public.set_job_execution(p_job uuid, p_ref text) returns void
language sql security definer set search_path = '' as $$
  update public.import_jobs set execution_ref = p_ref where id = p_job
$$;

-- Toma atómica del trabajo: una segunda ejecución del mismo identificador no hace nada.
create function public.claim_job(p_job uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs;
begin
  update public.import_jobs set status = 'running', started_at = now()
  where id = p_job and status = 'queued' returning * into j;
  if not found then
    return null;
  end if;

  if j.kind = 'ingest' then
    delete from public.layer_features where layer_version_id = j.layer_version_id;
    update public.layer_versions set status = 'processing' where id = j.layer_version_id;
  else
    update public.layer_versions set normalization_status = 'processing' where id = j.layer_version_id;
  end if;

  return (
    select jsonb_build_object(
      'job', to_jsonb(j),
      'version', to_jsonb(v) - 'footprint',
      'layer', to_jsonb(l),
      'original', (select to_jsonb(a) from public.layer_assets a
                   where a.layer_version_id = v.id and a.kind = 'original'))
    from public.layer_versions v join public.layers l on l.id = v.layer_id
    where v.id = j.layer_version_id);
end $$;

create function private.running_job(p_job uuid, p_kind text) returns public.import_jobs
language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs;
begin
  select * into j from public.import_jobs where id = p_job for update;
  if not found or j.status <> 'running' or j.kind <> p_kind then
    raise exception 'conflict: el trabajo no está en ejecución' using errcode = 'P0001';
  end if;
  return j;
end $$;

create function public.add_features(p_job uuid, p_features jsonb) returns integer
language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs := private.running_job(p_job, 'ingest');
  v_count integer;
begin
  insert into public.layer_features (layer_version_id, feature_index, geom, properties)
  select j.layer_version_id, (f ->> 'index')::integer,
         extensions.st_setsrid(extensions.st_geomfromgeojson(f ->> 'geometry'), 4326),
         coalesce(f -> 'properties', '{}'::jsonb)
  from jsonb_array_elements(p_features) as f;
  get diagnostics v_count = row_count;
  return v_count;
end $$;

create function private.insert_asset(p_version uuid, p_asset jsonb, p_parent uuid, p_grid uuid) returns uuid
language sql security definer set search_path = '' as $$
  insert into public.layer_assets (layer_version_id, kind, bucket, object_path, size_bytes, sha256,
    content_type, derived_from, grid_id, processing)
  values (p_version, p_asset ->> 'kind', p_asset ->> 'bucket', p_asset ->> 'object_path',
    (p_asset ->> 'size_bytes')::bigint, p_asset ->> 'sha256', p_asset ->> 'content_type',
    p_parent, p_grid, coalesce(p_asset -> 'processing', '{}'::jsonb))
  returning id
$$;

create function private.number_array(p jsonb) returns double precision[]
language sql immutable set search_path = '' as $$
  select case when jsonb_typeof(p) = 'array'
    then (select array_agg(value::double precision order by ordinality) from jsonb_array_elements_text(p) with ordinality)
  end
$$;

-- Cierre transaccional: la versión solo pasa a «válida» si todo queda registrado.
create function public.complete_ingest(p_job uuid, r jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs := private.running_job(p_job, 'ingest');
  v public.layer_versions;
  v_category text;
  v_original uuid;
  v_grid uuid := (r ->> 'grid_id')::uuid;
  v_extent double precision[] := private.number_array(r -> 'extent_wgs84');
  v_stored integer;
  a jsonb;
  g jsonb := r -> 'grid';
begin
  select * into v from public.layer_versions where id = j.layer_version_id for update;
  select category into v_category from public.layers where id = v.layer_id;

  if v.data_type = 'vector' then
    select count(*) into v_stored from public.layer_features where layer_version_id = v.id;
    if v_stored = 0 or v_stored <> (r ->> 'feature_count')::integer then
      raise exception 'conflict: las entidades guardadas (%) no coinciden con las leídas', v_stored using errcode = 'P0001';
    end if;
    if v_category = 'perimeter' and exists (
      select 1 from public.layer_features where layer_version_id = v.id and extensions.st_dimension(geom) <> 2) then
      raise exception 'conflict: el perímetro debe ser poligonal' using errcode = 'P0001';
    end if;
  end if;

  v_original := private.insert_asset(v.id, r -> 'original', null, null);

  if jsonb_typeof(g) = 'object' then
    insert into public.grids (id, perimeter_version_id, epsg, resolution_m, min_x, min_y, max_x, max_y, width, height, cells_inside)
    values ((g ->> 'id')::uuid, v.id, (g ->> 'epsg')::integer, (g ->> 'resolution_m')::numeric,
      (g ->> 'min_x')::double precision, (g ->> 'min_y')::double precision,
      (g ->> 'max_x')::double precision, (g ->> 'max_y')::double precision,
      (g ->> 'width')::integer, (g ->> 'height')::integer, (g ->> 'cells_inside')::integer)
    returning id into v_grid;
  end if;

  for a in select * from jsonb_array_elements(coalesce(r -> 'assets', '[]'::jsonb)) loop
    perform private.insert_asset(v.id, a, v_original, v_grid);
  end loop;

  update public.layer_versions set
    status = 'valid',
    -- Un archivo marcado como material de prueba no puede perder la marca.
    is_test_material = is_test_material or coalesce((r ->> 'is_test_material')::boolean, false),
    crs_original = r ->> 'crs_original',
    crs_processed = r ->> 'crs_processed',
    extent_wgs84 = v_extent,
    footprint = case when v_extent is not null and v_extent[1] < v_extent[3] and v_extent[2] < v_extent[4]
      then extensions.st_makeenvelope(v_extent[1], v_extent[2], v_extent[3], v_extent[4], 4326) end,
    feature_count = (r ->> 'feature_count')::integer,
    geometry_types = (select array_agg(value) from jsonb_array_elements_text(coalesce(r -> 'geometry_types', '[]'::jsonb))),
    perimeter_coverage_pct = (r ->> 'coverage_pct')::numeric,
    raster_metadata = r -> 'raster_metadata',
    validation_errors = '[]'::jsonb,
    validation_warnings = coalesce(r -> 'warnings', '[]'::jsonb),
    processing_info = coalesce(r -> 'processing_info', '{}'::jsonb),
    normalization_status = coalesce(r ->> 'normalization_status', 'done'),
    normalization_error = r ->> 'normalization_error',
    grid_id = v_grid
  where id = v.id;

  update public.import_jobs set status = 'succeeded', finished_at = now() where id = p_job;
  perform private.audit(j.requested_by, 'layer_version.validated', 'layer_version', v.id::text,
    jsonb_build_object('job_id', p_job));
end $$;

create function public.complete_normalize(p_job uuid, r jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs := private.running_job(p_job, 'normalize');
  v_original uuid;
  v_grid uuid := (r ->> 'grid_id')::uuid;
  a jsonb;
begin
  select id into v_original from public.layer_assets
  where layer_version_id = j.layer_version_id and kind = 'original';

  for a in select * from jsonb_array_elements(r -> 'assets') loop
    perform private.insert_asset(j.layer_version_id, a, v_original, v_grid);
  end loop;

  update public.layer_versions set
    normalization_status = 'done',
    normalization_error = null,
    grid_id = v_grid,
    crs_processed = r ->> 'crs_processed',
    perimeter_coverage_pct = (r ->> 'coverage_pct')::numeric,
    processing_info = processing_info || coalesce(r -> 'processing_info', '{}'::jsonb),
    validation_warnings = coalesce(r -> 'warnings', validation_warnings)
  where id = j.layer_version_id;

  update public.import_jobs set status = 'succeeded', finished_at = now() where id = p_job;
  perform private.audit(j.requested_by, 'layer_version.normalized', 'layer_version', j.layer_version_id::text,
    jsonb_build_object('job_id', p_job, 'grid_id', v_grid));
end $$;

create function public.fail_job(p_job uuid, p_outcome text, p_code text, p_message text,
  p_errors jsonb default '[]'::jsonb, p_original jsonb default null)
returns void language plpgsql security definer set search_path = '' as $$
declare
  j public.import_jobs;
begin
  select * into j from public.import_jobs where id = p_job for update;
  if not found or j.status not in ('queued', 'running') then
    return;
  end if;

  update public.import_jobs
  set status = 'failed', error_code = p_code, error_message = p_message, finished_at = now()
  where id = p_job;

  if j.kind = 'ingest' then
    delete from public.layer_features where layer_version_id = j.layer_version_id;
    update public.layer_versions set
      status = case when p_outcome = 'invalid' then 'invalid' else 'failed' end,
      validation_errors = coalesce(p_errors, '[]'::jsonb)
    where id = j.layer_version_id;
    -- El archivo rechazado también queda trazado.
    if p_outcome = 'invalid' and jsonb_typeof(p_original) = 'object' then
      perform private.insert_asset(j.layer_version_id, p_original, null, null);
    end if;
  else
    update public.layer_versions set normalization_status = 'failed', normalization_error = p_message
    where id = j.layer_version_id;
  end if;

  perform private.audit(j.requested_by,
    case when p_outcome = 'invalid' then 'layer_version.rejected' else 'job.failed' end,
    'layer_version', j.layer_version_id::text, jsonb_build_object('job_id', p_job, 'code', p_code));
end $$;

-- Cuadrícula de referencia: perímetro real antes que material de prueba, publicado antes que
-- no publicado y, entre iguales, el más reciente.
create function public.reference_grid() returns jsonb
language sql stable security invoker set search_path = '' as $$
  select to_jsonb(g) || jsonb_build_object(
    'is_test_material', v.is_test_material,
    'perimeter', (select extensions.st_asgeojson(extensions.st_union(f.geom), 9)::jsonb
                  from public.layer_features f where f.layer_version_id = v.id))
  from public.grids g
  join public.layer_versions v on v.id = g.perimeter_version_id
  where v.status = 'valid'
  order by v.is_test_material, (v.published_at is null), v.created_at desc
  limit 1
$$;

-- ---------------------------------------------------------------------------
-- Publicación
-- ---------------------------------------------------------------------------
create function public.publish_layer_version(p_actor uuid, p_version uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v public.layer_versions;
begin
  perform private.require_permission(p_actor, 'layers.publish');
  select * into v from public.layer_versions where id = p_version for update;
  if not found then
    raise exception 'not_found: la versión no existe' using errcode = 'P0002';
  end if;
  if v.is_test_material then
    raise exception 'conflict: el material de prueba no se publica en el visor' using errcode = 'P0001';
  end if;
  if v.status <> 'valid' then
    raise exception 'conflict: solo se publican versiones válidas' using errcode = 'P0001';
  end if;
  if v.data_type <> 'vector' then
    raise exception 'conflict: en esta entrega solo se publican capas vectoriales' using errcode = 'P0001';
  end if;
  if length(v.license_terms) < 3 then
    raise exception 'conflict: registra las condiciones de uso de la fuente antes de publicar' using errcode = 'P0001';
  end if;

  update public.layer_versions set published_at = null, published_by = null
  where layer_id = v.layer_id and published_at is not null and id <> p_version;
  update public.layer_versions set published_at = now(), published_by = p_actor where id = p_version;
  perform private.audit(p_actor, 'layer_version.published', 'layer_version', p_version::text);
end $$;

create function public.unpublish_layer_version(p_actor uuid, p_version uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_permission(p_actor, 'layers.publish');
  update public.layer_versions set published_at = null, published_by = null where id = p_version;
  if not found then
    raise exception 'not_found: la versión no existe' using errcode = 'P0002';
  end if;
  perform private.audit(p_actor, 'layer_version.unpublished', 'layer_version', p_version::text);
end $$;

-- ---------------------------------------------------------------------------
-- Consulta pública (sin cuenta): solo lo publicado y sin datos personales ni atributos de origen.
-- ---------------------------------------------------------------------------
create function public.published_layers()
returns table (version_id uuid, layer_name text, category text, version_number integer,
  source_name text, source_organization text, source_url text, source_date date, license_terms text,
  published_at timestamptz, feature_count integer, extent_wgs84 double precision[])
language sql stable security definer set search_path = '' as $$
  select v.id, l.name, l.category, v.version_number, s.name, s.organization, v.source_url, v.source_date,
         v.license_terms, v.published_at, v.feature_count, v.extent_wgs84
  from public.layer_versions v
  join public.layers l on l.id = v.layer_id
  join public.data_sources s on s.id = v.source_id
  where v.published_at is not null and v.status = 'valid' and not v.is_test_material
  order by (l.category <> 'perimeter'), l.name
$$;

create function public.published_layer_geojson(p_version uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('type', 'FeatureCollection', 'features', coalesce(jsonb_agg(
    jsonb_build_object('type', 'Feature', 'geometry', extensions.st_asgeojson(f.geom, 6)::jsonb,
      'properties', jsonb_build_object('index', f.feature_index)) order by f.feature_index), '[]'::jsonb))
  from public.layer_features f
  join public.layer_versions v on v.id = f.layer_version_id
  where v.id = p_version and v.published_at is not null and v.status = 'valid' and not v.is_test_material
$$;

-- Consulta técnica: se ejecuta con los permisos (RLS) de quien pregunta.
create function public.layer_version_geojson(p_version uuid) returns jsonb
language sql stable security invoker set search_path = '' as $$
  select jsonb_build_object('type', 'FeatureCollection', 'features', coalesce(jsonb_agg(
    jsonb_build_object('type', 'Feature', 'geometry', extensions.st_asgeojson(f.geom, 7)::jsonb,
      'properties', f.properties) order by f.feature_index), '[]'::jsonb))
  from public.layer_features f
  join public.layer_versions v on v.id = f.layer_version_id
  where v.id = p_version and v.status = 'valid'
$$;

-- ---------------------------------------------------------------------------
-- RLS y permisos
-- ---------------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array['data_sources', 'layers', 'layer_versions', 'grids', 'layer_assets', 'layer_features', 'import_jobs']
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated, service_role', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('grant select, insert, update, delete on public.%I to service_role', t);
    execute format('create policy %I on public.%I for select to authenticated using ((select private.has_permission(%L)))',
      t || '_read', t, 'layers.read');
  end loop;
end $$;

revoke execute on all functions in schema private from public, anon, authenticated, service_role;
grant execute on function private.has_permission(text) to authenticated;

do $$
declare
  f text;
begin
  foreach f in array array[
    'create_upload(uuid, jsonb)', 'request_job(uuid, uuid, text, integer)', 'set_job_execution(uuid, text)',
    'claim_job(uuid)', 'add_features(uuid, jsonb)', 'complete_ingest(uuid, jsonb)', 'complete_normalize(uuid, jsonb)',
    'fail_job(uuid, text, text, text, jsonb, jsonb)', 'publish_layer_version(uuid, uuid)',
    'unpublish_layer_version(uuid, uuid)']
  loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;

revoke execute on function public.reference_grid() from public, anon;
grant execute on function public.reference_grid() to authenticated, service_role;
revoke execute on function public.layer_version_geojson(uuid) from public, anon;
grant execute on function public.layer_version_geojson(uuid) to authenticated, service_role;
revoke execute on function public.published_layers() from public;
grant execute on function public.published_layers() to anon, authenticated, service_role;
revoke execute on function public.published_layer_geojson(uuid) from public;
grant execute on function public.published_layer_geojson(uuid) to anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- Storage privado
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit)
values ('geodata', 'geodata', false, 52428800)
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit;

-- Solo se puede subir exactamente el archivo que la API registró para esa persona y que sigue pendiente.
create function private.can_upload_object(p_name text) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.has_permission('layers.import') and exists (
    select 1 from public.layer_versions v
    where v.upload_path = p_name and v.created_by = (select auth.uid()) and v.status = 'awaiting_upload')
$$;
revoke execute on function private.can_upload_object(text) from public;
grant execute on function private.can_upload_object(text) to authenticated;

create policy geoflood_upload_registered on storage.objects for insert to authenticated
  with check (bucket_id = 'geodata' and private.can_upload_object(name));

create policy geoflood_read_internal on storage.objects for select to authenticated
  using (bucket_id = 'geodata' and ((select private.has_permission('layers.read')) or private.can_upload_object(name)));
-- Sin políticas de UPDATE ni DELETE: los originales no se sobrescriben desde el navegador.
