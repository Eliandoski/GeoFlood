-- GeoFlood-AI · Permitir publicar un modelo que no cumple la meta, marcado como preliminar.
--
-- Decisión del equipo del 2026-12-09 para que el público pueda probar el sistema. La meta de la ERS no
-- cambia y el modelo sigue figurando como no aceptado: published_map() devuelve «accepted» para que el
-- visor lo advierta. Se mantienen las demás condiciones (terminado, real, con clases y con condiciones
-- de uso de sus fuentes) y el permiso para publicar.

alter table public.models drop constraint models_publication_rules;
alter table public.models add constraint models_publication_rules check (
  published_at is null or (status = 'succeeded' and not is_test_material));

create or replace function public.publish_model(p_actor uuid, p_model uuid) returns void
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

create or replace function public.published_map() returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'model_id', m.id,
    'accepted', coalesce((m.summary -> 'target' ->> 'met')::boolean, false),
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
