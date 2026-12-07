-- Informe de solo lectura: archivos derivados de Storage sin registro y registros sin archivo.
--
--   supabase db query --linked --read-only -f scripts/verify/derivados_sin_registro.sql
--
-- «Derivados» son los que generan los trabajos: processed/, runs/ y models/. Un trabajo que se cae a
-- mitad (reinicio del servicio, corte) puede dejar archivos subidos sin registro. Los de menos de un día
-- pueden ser de un trabajo en curso, por eso se cuentan aparte. Este informe no borra nada: si aparecen
-- archivos sin registro, revísalos y bórralos desde el panel de Storage.

with registrados as (
  select 'layer_assets' as tabla, object_path as ruta from public.layer_assets
  union all select 'run_variables', object_path from public.run_variables
  union all select 'run_variables (vista previa)', preview_path from public.run_variables
  union all select 'model_assets', object_path from public.model_assets
  union all select 'maps', object_path from public.maps
  union all select 'maps (vista previa)', preview_path from public.maps
), derivados as (
  select name, created_at, coalesce((metadata ->> 'size')::bigint, 0) as bytes
  from storage.objects
  where bucket_id = 'geodata' and (name like 'processed/%' or name like 'runs/%' or name like 'models/%')
)
select 'archivos sin registro' as concepto,
       count(*) as cantidad,
       count(*) filter (where created_at < now() - interval '1 day') as de_mas_de_un_dia,
       coalesce(sum(bytes) filter (where created_at < now() - interval '1 day'), 0) as bytes_de_mas_de_un_dia
from derivados where name not in (select ruta from registrados)
union all
select 'registros sin archivo (' || tabla || ')', count(*), count(*), 0
from registrados
where ruta not in (select name from storage.objects where bucket_id = 'geodata')
group by tabla
order by 1;
