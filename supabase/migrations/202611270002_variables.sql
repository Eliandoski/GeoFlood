-- GeoFlood-AI · Módulo 2: ejecuciones de cálculo de variables (RF-005).
--
-- Modelo: Ejecución N:M Versión de capa (entradas) · Ejecución 1:N Variable (archivos en Storage).
-- Igual que en el módulo 1, el navegador solo lee y toda escritura pasa por funciones del backend.

create table public.analysis_runs (
  id uuid primary key default gen_random_uuid(),
  grid_id uuid not null references public.grids (id) on delete cascade,
  parameters jsonb not null default '{}'::jsonb,
  status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  is_test_material boolean not null default false,
  requested_by uuid not null,
  error_code text,
  error_message text,
  warnings jsonb not null default '[]'::jsonb,
  processing_info jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index analysis_runs_created_idx on public.analysis_runs (created_at desc);
-- Un solo cálculo activo a la vez.
create unique index analysis_runs_one_active_idx on public.analysis_runs ((true))
  where status in ('queued', 'running');

create table public.run_inputs (
  run_id uuid not null references public.analysis_runs (id) on delete cascade,
  layer_version_id uuid not null references public.layer_versions (id) on delete cascade,
  role text not null check (role in ('waterways', 'road_network')),
  primary key (run_id, role)
);
create index run_inputs_version_idx on public.run_inputs (layer_version_id);

create table public.run_variables (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references public.analysis_runs (id) on delete cascade,
  code text not null,
  name text not null,
  unit text not null,
  bucket text not null,
  object_path text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  preview_path text not null,
  preview_bounds double precision[] not null check (array_length(preview_bounds, 1) = 4),
  scale jsonb not null,
  stats jsonb not null,
  parameters jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (run_id, code),
  unique (bucket, object_path)
);

create function public.request_variables(p_actor uuid, p jsonb, p_stale_minutes integer default 30)
returns uuid language plpgsql security definer set search_path = '' as $$
declare
  v_grid jsonb;
  v_run uuid;
  v_test boolean;
  v_role text;
  v_version public.layer_versions;
  v_category text;
  v_inputs integer := 0;
  v_radius integer := coalesce((p ->> 'density_radius_m')::integer, 500);
begin
  perform private.require_permission(p_actor, 'layers.process');
  if v_radius not between 100 and 2000 then
    raise exception 'conflict: el radio de densidad debe estar entre 100 y 2000 m' using errcode = 'P0001';
  end if;

  v_grid := public.reference_grid();
  if v_grid is null then
    raise exception 'conflict: primero importa un perímetro válido para tener cuadrícula' using errcode = 'P0001';
  end if;

  update public.analysis_runs set status = 'failed', error_code = 'timeout',
    error_message = 'El cálculo no terminó dentro del tiempo permitido.', finished_at = now()
  where status in ('queued', 'running')
    and coalesce(started_at, created_at) <= now() - make_interval(mins => p_stale_minutes);
  if exists (select 1 from public.analysis_runs where status in ('queued', 'running')) then
    raise exception 'conflict: ya hay un cálculo en curso' using errcode = 'P0001';
  end if;

  v_test := (v_grid ->> 'is_test_material')::boolean;
  insert into public.analysis_runs (grid_id, parameters, is_test_material, requested_by)
  values ((v_grid ->> 'id')::uuid, jsonb_build_object('density_radius_m', v_radius), v_test, p_actor)
  returning id into v_run;

  foreach v_role in array array['waterways', 'road_network'] loop
    continue when coalesce(p ->> (v_role || '_version_id'), '') = '';
    select * into v_version from public.layer_versions where id = (p ->> (v_role || '_version_id'))::uuid;
    if not found then
      raise exception 'not_found: la capa de entrada no existe' using errcode = 'P0002';
    end if;
    select category into v_category from public.layers where id = v_version.layer_id;
    if v_version.status <> 'valid' or v_category <> v_role then
      raise exception 'conflict: la entrada debe ser una capa válida del tipo correcto' using errcode = 'P0001';
    end if;
    insert into public.run_inputs (run_id, layer_version_id, role) values (v_run, v_version.id, v_role);
    v_test := v_test or v_version.is_test_material;
    v_inputs := v_inputs + 1;
  end loop;

  if v_inputs = 0 then
    raise exception 'conflict: elige al menos una capa de cauces o de vías' using errcode = 'P0001';
  end if;
  update public.analysis_runs set is_test_material = v_test where id = v_run;

  perform private.audit(p_actor, 'variables.requested', 'analysis_run', v_run::text,
    jsonb_build_object('density_radius_m', v_radius));
  return v_run;
end $$;

create function public.claim_run(p_run uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  r public.analysis_runs;
begin
  update public.analysis_runs set status = 'running', started_at = now()
  where id = p_run and status = 'queued' returning * into r;
  if not found then
    return null;
  end if;
  return jsonb_build_object(
    'run', to_jsonb(r),
    'grid', (
      select to_jsonb(g) || jsonb_build_object(
        'is_test_material', v.is_test_material,
        'perimeter', (select extensions.st_asgeojson(extensions.st_union(f.geom), 9)::jsonb
                      from public.layer_features f where f.layer_version_id = v.id))
      from public.grids g join public.layer_versions v on v.id = g.perimeter_version_id
      where g.id = r.grid_id),
    'inputs', (
      select jsonb_agg(jsonb_build_object('role', i.role, 'version_id', i.layer_version_id,
        'asset', (select jsonb_build_object('bucket', a.bucket, 'object_path', a.object_path, 'sha256', a.sha256)
                  from public.layer_assets a
                  where a.layer_version_id = i.layer_version_id and a.kind = 'processed_vector'
                  order by a.created_at desc limit 1)) order by i.role)
      from public.run_inputs i where i.run_id = r.id));
end $$;

create function public.complete_run(p_run uuid, r jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_run public.analysis_runs;
  x jsonb;
begin
  select * into v_run from public.analysis_runs where id = p_run for update;
  if not found or v_run.status <> 'running' then
    raise exception 'conflict: el cálculo no está en ejecución' using errcode = 'P0001';
  end if;
  if jsonb_array_length(coalesce(r -> 'variables', '[]'::jsonb)) = 0 then
    raise exception 'conflict: el cálculo no produjo variables' using errcode = 'P0001';
  end if;
  for x in select * from jsonb_array_elements(r -> 'variables') loop
    insert into public.run_variables (run_id, code, name, unit, bucket, object_path, size_bytes, sha256,
      preview_path, preview_bounds, scale, stats, parameters)
    values (p_run, x ->> 'code', x ->> 'name', x ->> 'unit', x ->> 'bucket', x ->> 'object_path',
      (x ->> 'size_bytes')::bigint, x ->> 'sha256', x ->> 'preview_path',
      private.number_array(x -> 'preview_bounds'), x -> 'scale', x -> 'stats', coalesce(x -> 'parameters', '{}'::jsonb));
  end loop;
  update public.analysis_runs set status = 'succeeded', finished_at = now(),
    warnings = coalesce(r -> 'warnings', '[]'::jsonb),
    processing_info = coalesce(r -> 'processing_info', '{}'::jsonb)
  where id = p_run;
  perform private.audit(v_run.requested_by, 'variables.computed', 'analysis_run', p_run::text);
end $$;

create function public.fail_run(p_run uuid, p_code text, p_message text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_actor uuid;
begin
  update public.analysis_runs set status = 'failed', error_code = p_code, error_message = p_message, finished_at = now()
  where id = p_run and status in ('queued', 'running')
  returning requested_by into v_actor;
  if found then
    perform private.audit(v_actor, 'variables.failed', 'analysis_run', p_run::text, jsonb_build_object('code', p_code));
  end if;
end $$;

do $$
declare
  t text;
begin
  foreach t in array array['analysis_runs', 'run_inputs', 'run_variables'] loop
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
  foreach f in array array['request_variables(uuid, jsonb, integer)', 'claim_run(uuid)', 'complete_run(uuid, jsonb)',
    'fail_run(uuid, text, text)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;
