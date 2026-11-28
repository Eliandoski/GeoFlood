-- GeoFlood-AI · Módulo 4: mapa de cinco clases y explicación SHAP (RF-009, RF-010, RIE-UI-002).
--
-- Un modelo guarda dos mapas (probabilidad y clases, con sus cortes), el archivo de contribuciones
-- por celda y un resumen de la importancia de cada variable.

do $$
declare
  c record;
begin
  for c in select conrelid::regclass as tabla, conname from pg_constraint
    where conrelid in ('public.maps'::regclass, 'public.model_assets'::regclass) and contype = 'c'
      and (pg_get_constraintdef(oid) like '%kind%' or pg_get_constraintdef(oid) like '%stats%')
  loop
    execute format('alter table %s drop constraint %I', c.tabla, c.conname);
  end loop;
end $$;

alter table public.model_assets add constraint model_assets_kind_check
  check (kind in ('model', 'dataset', 'contributions'));

alter table public.maps add column breaks double precision[];
alter table public.maps add column classes jsonb;
alter table public.maps add constraint maps_kind_check check (kind in ('probability', 'classes'));
alter table public.maps add constraint maps_values_check check (
  case kind
    when 'probability' then (stats ->> 'min')::numeric >= 0 and (stats ->> 'max')::numeric <= 1
    -- Cinco clases con sus seis límites ordenados.
    else (stats ->> 'min')::numeric >= 1 and (stats ->> 'max')::numeric <= 5
      and coalesce(array_length(breaks, 1), 0) = 6 and coalesce(jsonb_array_length(classes), 0) = 5
      and breaks[1] <= breaks[2] and breaks[2] < breaks[3] and breaks[3] < breaks[4]
      and breaks[4] < breaks[5] and breaks[5] < breaks[6]
  end);

create table public.model_shap (
  model_id uuid not null references public.models (id) on delete cascade,
  code text not null,
  mean_abs double precision not null check (mean_abs >= 0),
  mean double precision not null,
  share double precision not null check (share between 0 and 1),
  dependence jsonb not null,
  primary key (model_id, code)
);
-- Sin clave foránea hacia model_variables: PostgREST tomaría esta tabla como unión entre ambas y las
-- consultas de la aplicación quedarían ambiguas. La correspondencia se comprueba en complete_model.

alter table public.model_shap enable row level security;
revoke all on public.model_shap from anon, authenticated, service_role;
grant select on public.model_shap to authenticated;
grant select, insert, update, delete on public.model_shap to service_role;
create policy model_shap_read on public.model_shap for select to authenticated
  using ((select private.has_permission('layers.read')));

create or replace function public.complete_model(p_model uuid, r jsonb) returns void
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
  -- Quien envía explicación debe enviar el módulo 4 completo: clases, contribuciones e importancia.
  if r ? 'shap' and (
       jsonb_array_length(r -> 'shap') = 0
       or not exists (select 1 from jsonb_array_elements(r -> 'maps') x where x ->> 'kind' = 'classes')
       or not exists (select 1 from jsonb_array_elements(r -> 'assets') x where x ->> 'kind' = 'contributions')) then
    raise exception 'conflict: la clasificación o la explicación están incompletas' using errcode = 'P0001';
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
    scale, stats, breaks, classes)
  select p_model, x ->> 'kind', x ->> 'bucket', x ->> 'object_path', (x ->> 'size_bytes')::bigint, x ->> 'sha256',
         x ->> 'preview_path', private.number_array(x -> 'preview_bounds'), x -> 'scale', x -> 'stats',
         private.number_array(x -> 'breaks'), x -> 'classes'
  from jsonb_array_elements(r -> 'maps') as x;

  insert into public.model_shap (model_id, code, mean_abs, mean, share, dependence)
  select p_model, x ->> 'code', (x ->> 'mean_abs')::double precision, (x ->> 'mean')::double precision,
         (x ->> 'share')::double precision, x -> 'dependence'
  from jsonb_array_elements(coalesce(r -> 'shap', '[]'::jsonb)) as x;
  -- Solo se explican las variables que el modelo usa.
  if exists (
    select 1 from public.model_shap s where s.model_id = p_model and not exists (
      select 1 from public.model_variables v where v.model_id = p_model and v.code = s.code and v.included)) then
    raise exception 'conflict: la explicación incluye una variable que el modelo no usa' using errcode = 'P0001';
  end if;

  update public.models set status = 'succeeded', finished_at = now(),
    summary = coalesce(r -> 'summary', '{}'::jsonb),
    warnings = coalesce(r -> 'warnings', '[]'::jsonb),
    processing_info = coalesce(r -> 'processing_info', '{}'::jsonb)
  where id = p_model;
  perform private.audit(m.requested_by, 'model.trained', 'model', p_model::text,
    jsonb_build_object('target_met', r -> 'summary' -> 'target' -> 'met'));
end $$;
