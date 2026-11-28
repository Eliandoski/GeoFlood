-- Número de modelo consecutivo.
--
-- Una secuencia avanza aunque la transacción se revierta (ensayos y solicitudes rechazadas), así que
-- dejaba huecos. El número se asigna ahora a partir del último modelo registrado.

create function private.number_model() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.number is null then
    perform pg_advisory_xact_lock(hashtextextended('geoflood.models.number', 0));
    new.number := coalesce((select max(number) from public.models), 0) + 1;
  end if;
  return new;
end $$;
revoke execute on function private.number_model() from public;

alter table public.models alter column number drop default;
drop sequence public.models_number_seq;

-- Los modelos existentes se renumeran por orden de creación (solo cambian los que tenían huecos).
with ordered as (select id, row_number() over (order by created_at, id)::integer as n from public.models)
update public.models m set number = ordered.n from ordered where ordered.id = m.id and m.number <> ordered.n;

create trigger models_number before insert on public.models
  for each row execute function private.number_model();
