-- GeoFlood-AI · Administración: cuentas (RF-016), consulta de la bitácora (RF-014) e incidentes
-- y cambios operativos (RNF-OTR-003).

insert into public.permissions (code, description)
values ('operations.manage', 'Registrar y cerrar incidentes y cambios operativos.');
insert into public.role_permissions (role_code, permission_code)
values ('admin', 'operations.manage'), ('data_admin', 'operations.manage');

-- ---------------------------------------------------------------------------
-- Cuentas
-- ---------------------------------------------------------------------------
create function public.list_accounts(p_actor uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  perform private.require_permission(p_actor, 'users.manage');
  return (
    select coalesce(jsonb_agg(jsonb_build_object(
      'user_id', u.id, 'email', u.email, 'full_name', coalesce(p.full_name, ''),
      'is_active', coalesce(p.is_active, false), 'created_at', u.created_at, 'last_sign_in_at', u.last_sign_in_at,
      'roles', coalesce((select jsonb_agg(r.role_code order by r.role_code) from public.user_roles r
                         where r.user_id = u.id), '[]'::jsonb)) order by u.created_at), '[]'::jsonb)
    from auth.users u left join public.profiles p on p.user_id = u.id);
end $$;

-- Nombre, roles y estado de una cuenta. No borra nada: desactivar conserva el historial.
create function public.set_account(p_actor uuid, p_user uuid, p_full_name text, p_roles text[], p_active boolean)
returns void language plpgsql security definer set search_path = '' as $$
declare
  v_roles text[] := coalesce(p_roles, '{}');
  v_before jsonb;
begin
  perform private.require_permission(p_actor, 'users.manage');
  -- Cambios de cuentas de uno en uno: dos a la vez podrían dejar el sistema sin administradores.
  perform pg_advisory_xact_lock(hashtextextended('geoflood.accounts', 0));
  if not exists (select 1 from auth.users where id = p_user) then
    raise exception 'not_found: la cuenta no existe' using errcode = 'P0002';
  end if;
  if length(coalesce(p_full_name, '')) > 160 then
    raise exception 'conflict: el nombre es demasiado largo' using errcode = 'P0001';
  end if;
  if exists (select 1 from unnest(v_roles) r where not exists (select 1 from public.roles where code = r)) then
    raise exception 'conflict: hay un rol desconocido' using errcode = 'P0001';
  end if;
  if p_user = p_actor and (not p_active or not 'admin' = any (v_roles)) then
    raise exception 'conflict: no puedes desactivar tu cuenta ni quitarte el rol de administrador' using errcode = 'P0001';
  end if;

  select jsonb_build_object('roles', coalesce(jsonb_agg(role_code order by role_code), '[]'::jsonb),
    'is_active', (select is_active from public.profiles where user_id = p_user))
  into v_before from public.user_roles where user_id = p_user;

  insert into public.profiles (user_id, full_name, is_active)
  values (p_user, trim(coalesce(p_full_name, '')), p_active)
  on conflict (user_id) do update set full_name = excluded.full_name, is_active = excluded.is_active;
  delete from public.user_roles where user_id = p_user and not role_code = any (v_roles);
  insert into public.user_roles (user_id, role_code) select p_user, unnest(v_roles) on conflict do nothing;

  if not exists (
    select 1 from public.user_roles ur join public.profiles p on p.user_id = ur.user_id
    where ur.role_code = 'admin' and p.is_active) then
    raise exception 'conflict: debe quedar al menos una cuenta administradora activa' using errcode = 'P0001';
  end if;
  perform private.audit(p_actor, 'account.updated', 'user', p_user::text,
    jsonb_build_object('before', v_before, 'roles', to_jsonb(v_roles), 'is_active', p_active));
end $$;

-- Deja constancia de altas y cambios de contraseña hechos con la API de Auth.
create function public.record_account_event(p_actor uuid, p_user uuid, p_event text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_permission(p_actor, 'users.manage');
  if p_event not in ('account.created', 'account.password_reset') then
    raise exception 'conflict: evento desconocido' using errcode = 'P0001';
  end if;
  perform private.audit(p_actor, p_event, 'user', p_user::text);
end $$;

-- ---------------------------------------------------------------------------
-- Bitácora: consulta paginada con el nombre de quien actuó
-- ---------------------------------------------------------------------------
create function public.audit_entries(p_before bigint default null, p_action text default null, p_limit integer default 50)
returns table (id bigint, occurred_at timestamptz, actor_name text, actor_id uuid, action text,
  entity_type text, entity_id text, details jsonb)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.has_permission('audit.read') then
    raise exception 'forbidden: falta el permiso audit.read' using errcode = '42501';
  end if;
  return query
    select a.id, a.occurred_at, p.full_name, a.actor_id, a.action, a.entity_type, a.entity_id, a.details
    from public.audit_log a left join public.profiles p on p.user_id = a.actor_id
    where (p_before is null or a.id < p_before)
      -- El filtro es un prefijo: «model.» reúne todo lo de los modelos.
      and (coalesce(p_action, '') = '' or starts_with(a.action, p_action))
    order by a.id desc
    limit least(greatest(coalesce(p_limit, 50), 1), 200);
end $$;

-- ---------------------------------------------------------------------------
-- Incidentes y cambios operativos
-- ---------------------------------------------------------------------------
create table public.incidents (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('incident', 'change')),
  title text not null check (length(trim(title)) between 3 and 160),
  description text not null default '' check (length(description) <= 4000),
  severity text not null default 'low' check (severity in ('low', 'medium', 'high')),
  status text not null default 'open' check (status in ('open', 'resolved')),
  occurred_at timestamptz not null default now(),
  resolution text not null default '' check (length(resolution) <= 4000),
  resolved_at timestamptz,
  created_by uuid not null,
  resolved_by uuid,
  created_at timestamptz not null default now(),
  check ((status = 'resolved') = (resolved_at is not null))
);
create index incidents_occurred_idx on public.incidents (occurred_at desc);

create function public.record_incident(p_actor uuid, p jsonb) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  v_id uuid;
begin
  perform private.require_permission(p_actor, 'operations.manage');
  insert into public.incidents (kind, title, description, severity, occurred_at, created_by)
  values (p ->> 'kind', trim(p ->> 'title'), trim(coalesce(p ->> 'description', '')),
    coalesce(p ->> 'severity', 'low'), coalesce((p ->> 'occurred_at')::timestamptz, now()), p_actor)
  returning id into v_id;
  perform private.audit(p_actor, 'incident.recorded', 'incident', v_id::text, jsonb_build_object('kind', p ->> 'kind'));
  return v_id;
end $$;

create function public.resolve_incident(p_actor uuid, p_incident uuid, p_resolution text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_permission(p_actor, 'operations.manage');
  if length(trim(coalesce(p_resolution, ''))) < 3 then
    raise exception 'conflict: describe cómo se resolvió' using errcode = 'P0001';
  end if;
  update public.incidents set status = 'resolved', resolution = trim(p_resolution), resolved_at = now(), resolved_by = p_actor
  where id = p_incident and status = 'open';
  if not found then
    raise exception 'conflict: el registro no existe o ya está cerrado' using errcode = 'P0001';
  end if;
  perform private.audit(p_actor, 'incident.resolved', 'incident', p_incident::text);
end $$;

alter table public.incidents enable row level security;
revoke all on public.incidents from anon, authenticated, service_role;
grant select on public.incidents to authenticated;
grant select, insert, update on public.incidents to service_role;
create policy incidents_read on public.incidents for select to authenticated
  using ((select private.has_permission('audit.read')));

do $$
declare
  f text;
begin
  foreach f in array array['list_accounts(uuid)', 'set_account(uuid, uuid, text, text[], boolean)',
    'record_account_event(uuid, uuid, text)', 'record_incident(uuid, jsonb)', 'resolve_incident(uuid, uuid, text)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;

revoke execute on function public.audit_entries(bigint, text, integer) from public, anon;
grant execute on function public.audit_entries(bigint, text, integer) to authenticated;
