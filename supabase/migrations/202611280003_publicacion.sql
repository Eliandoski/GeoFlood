-- GeoFlood-AI · Módulo 5: publicación de mapas de susceptibilidad (RF-011, RIE-UI-001, RNF-OTR-004).
--
-- Solo se publica un modelo ACEPTADO (cumple la meta de la ERS), real, con sus clases y con las
-- condiciones de uso de todas sus fuentes. El público ve el mapa de clases; los GeoTIFF siguen privados.

-- Número de modelo, para nombrar versiones en pantallas y reportes.
alter table public.models add column number integer;
with ordered as (select id, row_number() over (order by created_at, id) as n from public.models)
update public.models m set number = ordered.n from ordered where ordered.id = m.id;
create sequence public.models_number_seq owned by public.models.number;
select setval('public.models_number_seq', coalesce((select max(number) from public.models), 0) + 1, false);
alter table public.models alter column number set default nextval('public.models_number_seq');
alter table public.models alter column number set not null;
alter table public.models add constraint models_number_key unique (number);
grant usage on sequence public.models_number_seq to service_role;

alter table public.models add column published_at timestamptz;
alter table public.models add column published_by uuid;
alter table public.models add constraint models_publication_rules check (
  published_at is null or (status = 'succeeded' and not is_test_material
    and coalesce((summary -> 'target' ->> 'met')::boolean, false)));
create unique index models_one_published_idx on public.models ((true)) where published_at is not null;

create function public.publish_model(p_actor uuid, p_model uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare
  m public.models;
begin
  perform private.require_permission(p_actor, 'layers.publish');
  select * into m from public.models where id = p_model for update;
  if not found then
    raise exception 'not_found: el modelo no existe' using errcode = 'P0002';
  end if;
  if m.status <> 'succeeded' then
    raise exception 'conflict: solo se publican modelos terminados' using errcode = 'P0001';
  end if;
  if m.is_test_material then
    raise exception 'conflict: el material de prueba no se publica en el visor' using errcode = 'P0001';
  end if;
  if not coalesce((m.summary -> 'target' ->> 'met')::boolean, false) then
    raise exception 'conflict: el modelo no está aceptado: no cumple la meta de AUC-ROC y Brier' using errcode = 'P0001';
  end if;
  if not exists (select 1 from public.maps where model_id = p_model and kind = 'classes') then
    raise exception 'conflict: el modelo no tiene mapa de clases' using errcode = 'P0001';
  end if;
  if exists (
    select 1 from public.layer_versions v where length(v.license_terms) < 3 and v.id in (
      select layer_version_id from public.model_inputs where model_id = p_model
      union select layer_version_id from public.run_inputs where run_id = m.variables_run_id)) then
    raise exception 'conflict: falta registrar las condiciones de uso de alguna fuente' using errcode = 'P0001';
  end if;
  update public.models set published_at = null, published_by = null where published_at is not null and id <> p_model;
  update public.models set published_at = now(), published_by = p_actor where id = p_model;
  perform private.audit(p_actor, 'model.published', 'model', p_model::text);
end $$;

create function public.unpublish_model(p_actor uuid, p_model uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_permission(p_actor, 'layers.publish');
  update public.models set published_at = null, published_by = null where id = p_model;
  if not found then
    raise exception 'not_found: el modelo no existe' using errcode = 'P0002';
  end if;
  perform private.audit(p_actor, 'model.unpublished', 'model', p_model::text);
end $$;

-- Consulta pública (sin cuenta): el mapa publicado, sin identificadores de personas ni archivos privados.
create function public.published_map() returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'model_id', m.id,
    'number', m.number,
    'generated_at', m.finished_at,
    'published_at', m.published_at,
    'auc', m.summary -> 'auc' -> 'mean',
    'brier', m.summary -> 'brier' -> 'mean',
    'valid_cells', m.summary -> 'valid_cells',
    'bucket', p.bucket,
    'preview_path', p.preview_path,
    'preview_bounds', p.preview_bounds,
    'colors', p.scale -> 'colors',
    'classes', p.classes,
    'sources', (
      select coalesce(jsonb_agg(jsonb_build_object('layer', l.name, 'category', l.category, 'source', s.name,
        'organization', s.organization, 'source_date', v.source_date, 'license_terms', v.license_terms)
        order by l.category, l.name), '[]'::jsonb)
      from public.layer_versions v
      join public.layers l on l.id = v.layer_id
      join public.data_sources s on s.id = v.source_id
      where v.id in (select layer_version_id from public.model_inputs where model_id = m.id
        union select layer_version_id from public.run_inputs where run_id = m.variables_run_id)))
  from public.models m
  join public.maps p on p.model_id = m.id and p.kind = 'classes'
  where m.published_at is not null and m.status = 'succeeded' and not m.is_test_material
$$;

-- El visitante solo puede leer la imagen del mapa de clases del modelo publicado.
create function private.is_published_preview(p_name text) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.maps p join public.models m on m.id = p.model_id
    where p.preview_path = p_name and p.kind = 'classes' and m.published_at is not null)
$$;
revoke execute on function private.is_published_preview(text) from public;
grant usage on schema private to anon;
grant execute on function private.is_published_preview(text) to anon, authenticated;

create policy geoflood_read_published on storage.objects for select to anon, authenticated
  using (bucket_id = 'geodata' and private.is_published_preview(name));

revoke execute on function public.publish_model(uuid, uuid) from public, anon, authenticated;
grant execute on function public.publish_model(uuid, uuid) to service_role;
revoke execute on function public.unpublish_model(uuid, uuid) from public, anon, authenticated;
grant execute on function public.unpublish_model(uuid, uuid) to service_role;
revoke execute on function public.published_map() from public;
grant execute on function public.published_map() to anon, authenticated, service_role;
