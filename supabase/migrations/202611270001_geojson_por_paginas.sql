-- Las capas densas (red vial, inventarios) no caben en una sola consulta: Supabase limita cada
-- sentencia a 3 s para visitantes y a 8 s para cuentas. Las geometrías se entregan por páginas y se
-- arman como texto, sin convertir cada entidad a jsonb.
--
-- `next` trae el último índice de la página; se pasa como `p_after` hasta que sea null.

drop function public.layer_version_geojson(uuid);
drop function public.published_layer_geojson(uuid);

-- Consulta técnica: se ejecuta con los permisos (RLS) de quien pregunta.
create function public.layer_version_geojson(p_version uuid, p_after integer default -1, p_limit integer default 2000)
returns json language sql stable security invoker set search_path = '' as $$
  with page as (
    select f.feature_index, f.geom, f.properties
    from public.layer_features f
    join public.layer_versions v on v.id = f.layer_version_id
    where f.layer_version_id = p_version and f.feature_index > p_after and v.status = 'valid'
    order by f.feature_index
    limit least(greatest(p_limit, 1), 5000)
  )
  select ('{"type":"FeatureCollection","next":'
    || case when count(*) = least(greatest(p_limit, 1), 5000) then max(feature_index)::text else 'null' end
    || ',"features":['
    || coalesce(string_agg('{"type":"Feature","geometry":' || extensions.st_asgeojson(geom, 6)
         || ',"properties":' || properties::text || '}', ',' order by feature_index), '')
    || ']}')::json
  from page
$$;

-- Consulta pública: solo lo publicado y sin atributos de origen.
create function public.published_layer_geojson(p_version uuid, p_after integer default -1, p_limit integer default 1000)
returns json language sql stable security definer set search_path = '' as $$
  with page as (
    select f.feature_index, f.geom
    from public.layer_features f
    join public.layer_versions v on v.id = f.layer_version_id
    where f.layer_version_id = p_version and f.feature_index > p_after
      and v.published_at is not null and v.status = 'valid' and not v.is_test_material
    order by f.feature_index
    limit least(greatest(p_limit, 1), 2000)
  )
  select ('{"type":"FeatureCollection","next":'
    || case when count(*) = least(greatest(p_limit, 1), 2000) then max(feature_index)::text else 'null' end
    || ',"features":['
    || coalesce(string_agg('{"type":"Feature","geometry":' || extensions.st_asgeojson(geom, 6)
         || ',"properties":{"index":' || feature_index || '}}', ',' order by feature_index), '')
    || ']}')::json
  from page
$$;

revoke execute on function public.layer_version_geojson(uuid, integer, integer) from public, anon;
grant execute on function public.layer_version_geojson(uuid, integer, integer) to authenticated, service_role;
revoke execute on function public.published_layer_geojson(uuid, integer, integer) from public;
grant execute on function public.published_layer_geojson(uuid, integer, integer) to anon, authenticated, service_role;
