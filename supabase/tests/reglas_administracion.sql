-- Reglas de cuentas, bitácora e incidentes. Todo se revierte:
--   npx supabase db query --linked -f supabase/tests/reglas_administracion.sql
begin;

do $$
declare
  jefe uuid := gen_random_uuid(); datos uuid := gen_random_uuid(); persona uuid := gen_random_uuid();
  lista jsonb; v_incident uuid; n integer;
begin
  insert into auth.users (id, email) values (jefe, 'sql-jefe@geoflood.test'), (datos, 'sql-datos@geoflood.test'),
    (persona, 'sql-persona@geoflood.test');
  perform public.grant_role('sql-jefe@geoflood.test', 'admin');
  perform public.grant_role('sql-datos@geoflood.test', 'data_admin');

  begin
    perform public.list_accounts(datos);
    raise exception 'FALLO: solo la administración lista cuentas';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.set_account(datos, persona, 'x', array['admin'], true);
    raise exception 'FALLO: solo la administración cambia cuentas';
  exception when insufficient_privilege then null;
  end;
  lista := public.list_accounts(jefe);
  if not exists (select 1 from jsonb_array_elements(lista) x where x ->> 'email' = 'sql-persona@geoflood.test'
                 and x -> 'roles' = '[]'::jsonb) then
    raise exception 'FALLO: la lista no incluye la cuenta sin rol';
  end if;

  perform public.set_account(jefe, persona, '  Persona de prueba ', array['analyst', 'planner'], true);
  if not private.user_has_permission(persona, 'layers.process')
     or (select full_name from public.profiles where user_id = persona) <> 'Persona de prueba' then
    raise exception 'FALLO: no se asignaron nombre y roles';
  end if;
  perform public.set_account(jefe, persona, 'Persona de prueba', array['planner'], false);
  if private.user_has_permission(persona, 'layers.read')
     or (select count(*) from public.user_roles where user_id = persona) <> 1 then
    raise exception 'FALLO: desactivar debe quitar el acceso y conservar la cuenta';
  end if;
  begin
    perform public.set_account(jefe, persona, 'x', array['superusuario'], true);
    raise exception 'FALLO: se aceptó un rol desconocido';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.set_account(jefe, jefe, 'x', array['analyst'], true);
    raise exception 'FALLO: la administración se quitó su propio rol';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  begin
    perform public.set_account(jefe, jefe, 'x', array['admin'], false);
    raise exception 'FALLO: la administración se desactivó';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  if (select details -> 'before' ->> 'is_active' from public.audit_log
      where action = 'account.updated' and entity_id = persona::text order by id desc limit 1) <> 'true'
     or exists (select 1 from public.audit_log where entity_id = persona::text and details::text like '%@%') then
    raise exception 'FALLO: la bitácora de cuentas debe guardar el estado anterior y ningún correo';
  end if;
  perform public.record_account_event(jefe, persona, 'account.password_reset');

  v_incident := public.record_incident(datos, jsonb_build_object('kind', 'incident', 'title', 'Prueba SQL', 'severity', 'high'));
  begin
    perform public.record_incident(persona, jsonb_build_object('kind', 'incident', 'title', 'Sin permiso'));
    raise exception 'FALLO: una cuenta desactivada registró un incidente';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.resolve_incident(datos, v_incident, '');
    raise exception 'FALLO: se cerró sin explicar';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;
  perform public.resolve_incident(datos, v_incident, 'Resuelto en la prueba');
  begin
    perform public.resolve_incident(datos, v_incident, 'Otra vez');
    raise exception 'FALLO: se cerró dos veces';
  exception when raise_exception then
    if sqlerrm like 'FALLO%' then raise; end if;
  end;

  perform set_config('request.jwt.claims', jsonb_build_object('sub', datos, 'role', 'authenticated')::text, true);
  set local role authenticated;
  select count(*) into n from public.audit_entries(null, 'incident.', 10) e where e.entity_id = v_incident::text;
  if n <> 2 then raise exception 'FALLO: el filtro de la bitácora no devuelve los dos eventos (%)', n; end if;
  if not exists (select 1 from public.incidents where id = v_incident and status = 'resolved') then
    raise exception 'FALLO: audit.read debe ver los incidentes';
  end if;
  begin
    update public.incidents set title = 'cambiado' where id = v_incident;
    raise exception 'FALLO: el navegador modificó un incidente';
  exception when insufficient_privilege then null;
  end;
  perform set_config('request.jwt.claims', jsonb_build_object('sub', persona, 'role', 'authenticated')::text, true);
  begin
    perform * from public.audit_entries();
    raise exception 'FALLO: sin permiso se leyó la bitácora';
  exception when insufficient_privilege then null;
  end;
  if exists (select 1 from public.incidents) then raise exception 'FALLO: sin permiso se leyeron incidentes'; end if;
  reset role;

  if has_function_privilege('authenticated', 'public.list_accounts(uuid)', 'EXECUTE')
     or has_function_privilege('anon', 'public.audit_entries(bigint, text, integer)', 'EXECUTE')
     or has_function_privilege('authenticated', 'public.set_account(uuid, uuid, text, text[], boolean)', 'EXECUTE')
     or has_table_privilege('anon', 'public.incidents', 'SELECT') then
    raise exception 'FALLO: permisos de más';
  end if;
end $$;

select 'OK: cuentas, bitácora, incidentes y permisos' as resultado;
rollback;
