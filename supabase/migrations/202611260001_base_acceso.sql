-- GeoFlood-AI · Base: PostGIS, cuentas, roles, permisos explícitos y bitácora.
-- Cubre RF-013, RF-014 (bitácora), RF-016 (modelo de roles) y RNF-CAL-005.

create extension if not exists postgis with schema extensions;

-- Esquema privado: funciones auxiliares que no se exponen por la API REST.
create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated, service_role;

-- Nada queda accesible por defecto: cada permiso se concede de forma explícita.
alter default privileges in schema public revoke all on tables from anon, authenticated, service_role;
alter default privileges in schema public revoke all on sequences from anon, authenticated, service_role;
alter default privileges in schema public revoke execute on functions from public, anon, authenticated, service_role;
alter default privileges in schema private revoke execute on functions from public;

-- ---------------------------------------------------------------------------
-- Catálogo de roles y permisos
-- ---------------------------------------------------------------------------
create table public.roles (
  code text primary key,
  name text not null,
  description text not null
);

create table public.permissions (
  code text primary key,
  description text not null
);

create table public.role_permissions (
  role_code text not null references public.roles (code) on delete cascade,
  permission_code text not null references public.permissions (code) on delete cascade,
  primary key (role_code, permission_code)
);

insert into public.roles (code, name, description) values
  ('admin',        'Administrador del sistema',            'Cuentas, roles, permisos y configuración general.'),
  ('data_admin',   'Administrador de datos geoespaciales', 'Capas, versiones y publicación.'),
  ('analyst',      'Analista SIG / hidrólogo',             'Preparación de datos y ejecución de procesos.'),
  ('risk_manager', 'Gestor municipal de riesgos',          'Consulta técnica.'),
  ('planner',      'Planificador urbano',                  'Consulta técnica.');

insert into public.permissions (code, description) values
  ('layers.read',    'Consultar capas internas, metadatos, archivos y trabajos.'),
  ('layers.import',  'Registrar importaciones y subir archivos originales.'),
  ('layers.process', 'Solicitar validación, procesamiento y normalización.'),
  ('layers.publish', 'Publicar y retirar capas del visor público.'),
  ('users.manage',   'Gestionar cuentas y asignar roles.'),
  ('audit.read',     'Consultar la bitácora de operaciones.');

insert into public.role_permissions (role_code, permission_code)
select 'admin', code from public.permissions
union all
select 'data_admin', unnest(array['layers.read', 'layers.import', 'layers.process', 'layers.publish', 'audit.read'])
union all
select 'analyst', unnest(array['layers.read', 'layers.import', 'layers.process'])
union all
select 'risk_manager', 'layers.read'
union all
select 'planner', 'layers.read';

-- ---------------------------------------------------------------------------
-- Cuentas del personal técnico y administrativo
-- ---------------------------------------------------------------------------
create table public.profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  full_name text not null default '',
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create table public.user_roles (
  user_id uuid not null references public.profiles (user_id) on delete cascade,
  role_code text not null references public.roles (code) on delete restrict,
  granted_at timestamptz not null default now(),
  primary key (user_id, role_code)
);

-- Una cuenta nueva no recibe ningún rol: sin rol no hay permisos.
create function private.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (user_id, full_name)
  values (new.id, coalesce(new.raw_user_meta_data ->> 'full_name', ''))
  on conflict (user_id) do nothing;
  return new;
end $$;

create trigger geoflood_on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

create function private.user_has_permission(p_user uuid, p_permission text) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1
    from public.profiles p
    join public.user_roles ur on ur.user_id = p.user_id
    join public.role_permissions rp on rp.role_code = ur.role_code
    where p.user_id = p_user and p.is_active and rp.permission_code = p_permission
  )
$$;

create function private.has_permission(p_permission text) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.user_has_permission((select auth.uid()), p_permission)
$$;

create function private.require_permission(p_user uuid, p_permission text) returns void
language plpgsql stable security definer set search_path = '' as $$
begin
  if p_user is null or not private.user_has_permission(p_user, p_permission) then
    raise exception 'forbidden: falta el permiso %', p_permission using errcode = '42501';
  end if;
end $$;

create function private.access_of(p_user uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'user_id', p.user_id,
    'full_name', p.full_name,
    'is_active', p.is_active,
    'roles', coalesce((
      select jsonb_agg(jsonb_build_object('code', r.code, 'name', r.name) order by r.code)
      from public.user_roles ur join public.roles r on r.code = ur.role_code
      where ur.user_id = p.user_id and p.is_active), '[]'::jsonb),
    'permissions', coalesce((
      select jsonb_agg(distinct rp.permission_code)
      from public.user_roles ur join public.role_permissions rp on rp.role_code = ur.role_code
      where ur.user_id = p.user_id and p.is_active), '[]'::jsonb))
  from public.profiles p
  where p.user_id = p_user
$$;

-- Acceso de la propia cuenta (lo usa el panel web).
create function public.my_access() returns jsonb
language sql stable security definer set search_path = '' as $$
  select private.access_of((select auth.uid()))
$$;

-- Acceso de cualquier cuenta (lo usa la API con la clave secreta).
create function public.get_user_access(p_user uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select private.access_of(p_user)
$$;

-- ---------------------------------------------------------------------------
-- Bitácora (solo se agregan filas). No guarda correos ni nombres.
-- ---------------------------------------------------------------------------
create table public.audit_log (
  id bigint generated always as identity primary key,
  occurred_at timestamptz not null default now(),
  actor_id uuid,
  action text not null,
  entity_type text not null,
  entity_id text,
  details jsonb not null default '{}'::jsonb
);

create index audit_log_occurred_idx on public.audit_log (occurred_at desc);

create function private.audit(p_actor uuid, p_action text, p_entity_type text, p_entity_id text, p_details jsonb default '{}'::jsonb)
returns void language sql security definer set search_path = '' as $$
  insert into public.audit_log (actor_id, action, entity_type, entity_id, details)
  values (p_actor, p_action, p_entity_type, p_entity_id, coalesce(p_details, '{}'::jsonb))
$$;

-- Asignación de roles. Se ejecuta desde el editor SQL de Supabase (o con la clave secreta).
create function public.grant_role(p_email text, p_role text) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_user uuid;
begin
  select id into v_user from auth.users where lower(email) = lower(trim(p_email));
  if v_user is null then
    raise exception 'No existe una cuenta con ese correo. Créala primero en Authentication > Users.';
  end if;
  if not exists (select 1 from public.roles where code = p_role) then
    raise exception 'Rol desconocido: %. Usa admin, data_admin, analyst, risk_manager o planner.', p_role;
  end if;
  insert into public.profiles (user_id) values (v_user) on conflict (user_id) do nothing;
  insert into public.user_roles (user_id, role_code) values (v_user, p_role) on conflict do nothing;
  perform private.audit((select auth.uid()), 'role.granted', 'user', v_user::text, jsonb_build_object('role', p_role));
  return format('Rol %s asignado.', p_role);
end $$;

create function public.revoke_role(p_email text, p_role text) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_user uuid;
begin
  select id into v_user from auth.users where lower(email) = lower(trim(p_email));
  if v_user is null then
    raise exception 'No existe una cuenta con ese correo.';
  end if;
  delete from public.user_roles where user_id = v_user and role_code = p_role;
  perform private.audit((select auth.uid()), 'role.revoked', 'user', v_user::text, jsonb_build_object('role', p_role));
  return format('Rol %s retirado.', p_role);
end $$;

-- ---------------------------------------------------------------------------
-- RLS y permisos
-- ---------------------------------------------------------------------------
alter table public.roles enable row level security;
alter table public.permissions enable row level security;
alter table public.role_permissions enable row level security;
alter table public.profiles enable row level security;
alter table public.user_roles enable row level security;
alter table public.audit_log enable row level security;

revoke all on public.roles, public.permissions, public.role_permissions, public.profiles,
  public.user_roles, public.audit_log from anon, authenticated, service_role;

grant select on public.roles, public.permissions, public.role_permissions to authenticated, service_role;
grant select on public.profiles, public.user_roles, public.audit_log to authenticated;
grant select, insert, update, delete on public.profiles, public.user_roles to service_role;
grant select, insert on public.audit_log to service_role;

create policy roles_read on public.roles for select to authenticated using (true);
create policy permissions_read on public.permissions for select to authenticated using (true);
create policy role_permissions_read on public.role_permissions for select to authenticated using (true);
create policy profiles_read on public.profiles for select to authenticated
  using (user_id = (select auth.uid()) or (select private.has_permission('users.manage')));
create policy user_roles_read on public.user_roles for select to authenticated
  using (user_id = (select auth.uid()) or (select private.has_permission('users.manage')));
create policy audit_read on public.audit_log for select to authenticated
  using ((select private.has_permission('audit.read')));

revoke execute on all functions in schema private from public, anon, authenticated, service_role;
grant execute on function private.has_permission(text) to authenticated;

revoke execute on function public.my_access() from public, anon;
grant execute on function public.my_access() to authenticated;
revoke execute on function public.get_user_access(uuid) from public, anon, authenticated;
grant execute on function public.get_user_access(uuid) to service_role;
revoke execute on function public.grant_role(text, text) from public, anon, authenticated;
grant execute on function public.grant_role(text, text) to service_role;
revoke execute on function public.revoke_role(text, text) from public, anon, authenticated;
grant execute on function public.revoke_role(text, text) to service_role;
