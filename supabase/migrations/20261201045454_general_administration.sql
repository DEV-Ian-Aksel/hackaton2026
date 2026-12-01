create table public.saferise_admin_events (
  id bigint generated always as identity primary key,
  actor_id uuid,
  entity text not null,
  entity_id text not null,
  operation text not null,
  occurred_at timestamptz not null default now()
);

alter table public.saferise_admin_events enable row level security;
revoke all on public.saferise_admin_events from anon, authenticated;
grant select on public.saferise_admin_events to authenticated;
create policy admin_events_read on public.saferise_admin_events
  for select to authenticated using ((select saferise_private.is_global_admin()));

create function saferise_private.record_admin_event()
returns trigger language plpgsql security definer set search_path = '' as $$
declare
  row_data jsonb;
begin
  if auth.uid() is not null then
    row_data := case when tg_op = 'DELETE' then to_jsonb(old) else to_jsonb(new) end;
    insert into public.saferise_admin_events (actor_id, entity, entity_id, operation)
    values (auth.uid(), tg_table_name, coalesce(row_data->>'id', row_data->>'institution_id'), tg_op);
  end if;
  return null;
end;
$$;
revoke all on function saferise_private.record_admin_event() from public, anon, authenticated;

create trigger record_admin_event after insert or update on public.institutions
  for each row execute function saferise_private.record_admin_event();
create trigger record_admin_event after insert or delete on public.institution_admins
  for each row execute function saferise_private.record_admin_event();
create trigger record_admin_event after insert or update on public.routes
  for each row execute function saferise_private.record_admin_event();
create trigger record_admin_event after insert or update on public.resources
  for each row execute function saferise_private.record_admin_event();
create trigger record_admin_event after update of is_active on public.questionnaires
  for each row when (old.is_active is distinct from new.is_active)
  execute function saferise_private.record_admin_event();

create function public.saferise_admin_overview()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  return jsonb_build_object(
    'accounts', (select count(*) from public.profiles),
    'diagnoses', (select count(*) from public.diagnoses),
    'institutions', (select count(*) from public.institutions),
    'published_routes', (select count(*) from public.routes where published),
    'pending_resources', (select count(*) from public.resources where institution_id is not null and not published),
    'institution_admins', (select count(distinct user_id) from public.institution_admins)
  );
end;
$$;

create function public.saferise_admin_institution_assignment(p_institution uuid, p_email text, p_enabled boolean)
returns boolean language plpgsql security definer set search_path = '' as $$
declare
  account uuid;
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  select id into strict account from auth.users where lower(email) = lower(btrim(p_email));
  if p_enabled then
    insert into public.institution_admins (institution_id, user_id)
    values (p_institution, account) on conflict do nothing;
  else
    delete from public.institution_admins where institution_id = p_institution and user_id = account;
  end if;
  return true;
exception when no_data_found or too_many_rows then
  return false;
end;
$$;

create policy questionnaires_admin_read on public.questionnaires
  for select to authenticated using ((select saferise_private.is_global_admin()));
create policy questions_admin_read on public.questions
  for select to authenticated using ((select saferise_private.is_global_admin()));
create policy options_admin_read on public.question_options
  for select to authenticated using ((select saferise_private.is_global_admin()));

create function public.saferise_admin_activate_questionnaire(p_questionnaire bigint)
returns boolean language plpgsql security definer set search_path = '' as $$
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  lock table public.questionnaires in share row exclusive mode;
  if not exists (select 1 from public.questions where questionnaire_id = p_questionnaire)
    or exists (
      select 1 from public.questions q where q.questionnaire_id = p_questionnaire
        and not exists (select 1 from public.question_options o where o.question_id = q.id)
    ) then
    return false;
  end if;
  update public.questionnaires set is_active = false where is_active and id <> p_questionnaire;
  update public.questionnaires set is_active = true where id = p_questionnaire and not is_active;
  return true;
end;
$$;

revoke all on function public.saferise_admin_overview() from public, anon;
revoke all on function public.saferise_admin_institution_assignment(uuid, text, boolean) from public, anon;
revoke all on function public.saferise_admin_activate_questionnaire(bigint) from public, anon;
grant execute on function public.saferise_admin_overview() to authenticated;
grant execute on function public.saferise_admin_institution_assignment(uuid, text, boolean) to authenticated;
grant execute on function public.saferise_admin_activate_questionnaire(bigint) to authenticated;
