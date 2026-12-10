-- Reglas de publicación de mapas (módulo 5). Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_publicacion.sql
begin;

do $$
declare
  admin uuid := gen_random_uuid(); analista uuid := gen_random_uuid(); v_source uuid; v_layer uuid;
  v_perimeter uuid := gen_random_uuid(); v_inventory uuid := gen_random_uuid(); v_grid uuid; v_run uuid;
  v_good uuid; v_other uuid; v_bad uuid; publicado jsonb; v_id uuid;
begin
  insert into auth.users (id, email) values (admin, 'sql-publica@geoflood.test'), (analista, 'sql-analista@geoflood.test');
  perform public.grant_role('sql-publica@geoflood.test', 'data_admin');
  perform public.grant_role('sql-analista@geoflood.test', 'analyst');
  -- Solo dentro de esta transacción: se retira cualquier publicación real para probar desde cero.
  update public.models set published_at = null, published_by = null where published_at is not null;

  insert into public.data_sources (name) values ('SQL publicación') returning id into v_source;
  insert into public.layers (category, data_type, name) values ('perimeter', 'vector', 'SQL perímetro pub')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, license_terms,
    status, upload_path, original_filename, declared_size_bytes)
  values (v_perimeter, v_layer, 'vector', 1, v_source, '2026-01-01', 'SQL', 'valid', 'uploads/sql/pp.geojson', 'pp.geojson', 1);
  insert into public.grids (perimeter_version_id, epsg, resolution_m, min_x, min_y, max_x, max_y, width, height, cells_inside)
  values (v_perimeter, 32617, 12.5, 0, 0, 1250, 1250, 100, 100, 10000) returning id into v_grid;
  insert into public.layers (category, data_type, name) values ('flood_inventory', 'vector', 'SQL inventario pub')
  returning id into v_layer;
  insert into public.layer_versions (id, layer_id, data_type, version_number, source_id, source_date, license_terms,
    status, upload_path, original_filename, declared_size_bytes)
  values (v_inventory, v_layer, 'vector', 1, v_source, '2026-01-01', '', 'valid', 'uploads/sql/pi.geojson', 'pi.geojson', 1);
  insert into public.analysis_runs (grid_id, status, requested_by) values (v_grid, 'succeeded', admin) returning id into v_run;

  insert into public.models (variables_run_id, grid_id, parameters, status, requested_by, finished_at, summary)
  values (v_run, v_grid, '{}', 'succeeded', admin, now(),
    '{"target": {"met": true}, "auc": {"mean": 0.95}, "brier": {"mean": 0.08}, "valid_cells": 5}') returning id into v_good;
  insert into public.models (variables_run_id, grid_id, parameters, status, requested_by, finished_at, summary)
  values (v_run, v_grid, '{}', 'succeeded', admin, now(), '{"target": {"met": true}}') returning id into v_other;
  insert into public.models (variables_run_id, grid_id, parameters, status, requested_by, finished_at, summary)
  values (v_run, v_grid, '{}', 'succeeded', admin, now(), '{"target": {"met": false}}') returning id into v_bad;
  if (select max(number) - min(number) from public.models where id in (v_good, v_other, v_bad)) <> 2
     or (select max(number) from public.models) <> (select count(*) from public.models) then
    raise exception 'FALLO: los números de modelo deben ser consecutivos';
  end if;
  foreach v_id in array array[v_good, v_other, v_bad] loop
    insert into public.model_inputs (model_id, layer_version_id, role) values (v_id, v_inventory, 'flood_inventory');
    insert into public.maps (model_id, kind, bucket, object_path, size_bytes, sha256, preview_path, preview_bounds,
      scale, stats, breaks, classes)
    values (v_id, 'classes', 'geodata', 'models/' || v_id || '/c.tif', 1, repeat('a', 64), 'models/' || v_id || '/c.png',
      array[0, 0, 1, 1]::double precision[], '{"colors": []}', '{"min": 1, "max": 5}',
      array[0.1, 0.2, 0.3, 0.4, 0.5, 0.6]::double precision[], '[1, 2, 3, 4, 5]');
  end loop;

  begin
    perform public.publish_model(analista, v_good);
    raise exception 'FALLO: el analista no debe publicar';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.publish_model(admin, v_good);
    raise exception 'FALLO: se publicó sin condiciones de uso de una fuente';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  update public.layer_versions set license_terms = 'Citar la fuente' where id = v_inventory;
  update public.models set is_test_material = true where id = v_other;
  begin
    perform public.publish_model(admin, v_other);
    raise exception 'FALLO: se publicó material de prueba';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  update public.models set is_test_material = false where id = v_other;

  if public.published_map() is not null then raise exception 'FALLO: no debería haber mapa publicado'; end if;
  perform public.publish_model(admin, v_good);
  publicado := public.published_map();
  if publicado ->> 'model_id' <> v_good::text or jsonb_array_length(publicado -> 'sources') <> 1
     or publicado::text like '%published_by%' or publicado::text like '%' || admin::text || '%'
     or publicado::text like '%.tif%' then
    raise exception 'FALLO: la consulta pública expone de más o no coincide: %', publicado;
  end if;
  if not private.is_published_preview('models/' || v_good || '/c.png')
     or private.is_published_preview('models/' || v_good || '/c.tif')
     or private.is_published_preview('models/' || v_other || '/c.png') then
    raise exception 'FALLO: solo la imagen del mapa publicado es pública';
  end if;
  perform public.publish_model(admin, v_other);
  if (select count(*) from public.models where published_at is not null) <> 1
     or public.published_map() ->> 'model_id' <> v_other::text then
    raise exception 'FALLO: debe haber un solo modelo publicado';
  end if;
  if not (public.published_map() ->> 'accepted')::boolean then
    raise exception 'FALLO: un modelo aceptado debe figurar como aceptado';
  end if;
  -- Un modelo que no cumple la meta se puede publicar, pero queda marcado como no aceptado.
  perform public.publish_model(admin, v_bad);
  if public.published_map() ->> 'model_id' <> v_bad::text or (public.published_map() ->> 'accepted')::boolean then
    raise exception 'FALLO: el modelo no aceptado debe publicarse marcado como preliminar';
  end if;
  perform public.publish_model(admin, v_other);
  perform public.unpublish_model(admin, v_other);
  if public.published_map() is not null
     or (select count(*) from public.audit_log where action in ('model.published', 'model.unpublished')
         and entity_id in (v_good::text, v_other::text)) <> 4 then
    raise exception 'FALLO: retirar o auditar la publicación';
  end if;

  if has_table_privilege('anon', 'public.models', 'SELECT')
     or has_function_privilege('anon', 'public.publish_model(uuid, uuid)', 'EXECUTE')
     or has_function_privilege('authenticated', 'public.unpublish_model(uuid, uuid)', 'EXECUTE')
     or not has_function_privilege('anon', 'public.published_map()', 'EXECUTE')
     or has_function_privilege('anon', 'private.has_permission(text)', 'EXECUTE') then
    raise exception 'FALLO: permisos incorrectos';
  end if;
  set local role anon;
  perform public.published_map();
  begin
    perform 1 from public.maps limit 1;
    raise exception 'FALLO: el visitante leyó la tabla de mapas';
  exception when insufficient_privilege then null;
  end;
  -- La política de Storage se evalúa con la función pública: no debe fallar para un visitante.
  perform 1 from storage.objects where bucket_id = 'geodata' limit 1;
  reset role;
end $$;

select 'OK: publicación con marca de aceptado o preliminar, consulta pública y permisos' as resultado;
rollback;
