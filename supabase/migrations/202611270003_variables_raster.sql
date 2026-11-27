-- GeoFlood-AI · Módulo 2: variables a partir de rásteres (elevación, pendiente, TWI, SPI, NDVI, NDBI).
-- Los cálculos admiten además un modelo de elevación y una imagen satelital como entradas.

alter table public.run_inputs drop constraint run_inputs_role_check;
alter table public.run_inputs add constraint run_inputs_role_check
  check (role in ('waterways', 'road_network', 'elevation', 'satellite'));

create or replace function public.request_variables(p_actor uuid, p jsonb, p_stale_minutes integer default 30)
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
  v_resolution numeric := coalesce((p ->> 'hydrology_resolution_m')::numeric, 30);
begin
  perform private.require_permission(p_actor, 'layers.process');
  if v_radius not between 100 and 2000 then
    raise exception 'conflict: el radio de densidad debe estar entre 100 y 2000 m' using errcode = 'P0001';
  end if;
  if v_resolution not between 12.5 and 90 then
    raise exception 'conflict: la resolución hidrológica debe estar entre 12,5 y 90 m' using errcode = 'P0001';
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
  values ((v_grid ->> 'id')::uuid,
    jsonb_build_object('density_radius_m', v_radius, 'hydrology_resolution_m', v_resolution), v_test, p_actor)
  returning id into v_run;

  foreach v_role in array array['waterways', 'road_network', 'elevation', 'satellite'] loop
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
    raise exception 'conflict: elige al menos una capa de entrada' using errcode = 'P0001';
  end if;
  update public.analysis_runs set is_test_material = v_test where id = v_run;

  perform private.audit(p_actor, 'variables.requested', 'analysis_run', v_run::text,
    jsonb_build_object('density_radius_m', v_radius, 'hydrology_resolution_m', v_resolution));
  return v_run;
end $$;

-- Los vectores se leen de su archivo reproyectado; los rásteres, del original (con margen alrededor).
create or replace function public.claim_run(p_run uuid) returns jsonb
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
                  where a.layer_version_id = i.layer_version_id
                    and a.kind = case when i.role in ('elevation', 'satellite') then 'original' else 'processed_vector' end
                  order by a.created_at desc limit 1)) order by i.role)
      from public.run_inputs i where i.run_id = r.id));
end $$;
