-- General administrators can manage topic areas and questionnaire drafts.
-- Published/active content remains immutable so historical attempts stay reproducible.

alter table public.diagnosis_categories
  add column is_active boolean not null default true;

create policy diagnosis_categories_admin_read on public.diagnosis_categories
  for select to authenticated using ((select saferise_private.is_global_admin()));

create function public.saferise_admin_save_category(p_category bigint, p_name text, p_enabled boolean)
returns boolean language plpgsql security definer set search_path = '' as $$
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  if p_name is null or length(btrim(p_name)) not between 1 and 100 then
    raise exception 'Nombre de área inválido' using errcode = '22023';
  end if;
  if p_category is null then
    if not coalesce(p_enabled, true) then
      raise exception 'Una nueva área debe iniciar activa' using errcode = '22023';
    end if;
    insert into public.diagnosis_categories (name) values (btrim(p_name));
  else
    if not coalesce(p_enabled, true) and exists (
      select 1 from public.questions q join public.questionnaires f on f.id = q.questionnaire_id
      where q.category_id = p_category and f.is_active
    ) then
      raise exception 'Desactiva primero el cuestionario que usa esta área' using errcode = '55000';
    end if;
    update public.diagnosis_categories set name = btrim(p_name), is_active = coalesce(p_enabled, true)
      where id = p_category;
    if not found then return false; end if;
  end if;
  return true;
end;
$$;

create function public.saferise_admin_save_questionnaire(
  p_questionnaire bigint, p_title text, p_description text, p_questions jsonb
)
returns bigint language plpgsql security definer set search_path = '' as $$
declare
  form_id bigint;
  form_version integer;
  q jsonb;
  opt jsonb;
  q_id bigint;
  q_position integer := 0;
  option_position integer;
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  if p_title is null or length(btrim(p_title)) not between 1 and 180
      or length(coalesce(p_description, '')) > 1200
      or jsonb_typeof(p_questions) <> 'array'
      or jsonb_array_length(p_questions) not between 1 and 100 then
    raise exception 'Datos del cuestionario inválidos' using errcode = '22023';
  end if;

  if p_questionnaire is null then
    lock table public.questionnaires in share row exclusive mode;
    select coalesce(max(version), 0) + 1 into form_version from public.questionnaires;
    insert into public.questionnaires (title, version, description, is_active, scoring_mode)
      values (btrim(p_title), form_version, nullif(btrim(coalesce(p_description, '')), ''), false, 'normalized_100')
      returning id into form_id;
  else
    select id into form_id from public.questionnaires
      where id = p_questionnaire and not is_active for update;
    if form_id is null then
      raise exception 'Solo se pueden editar cuestionarios inactivos' using errcode = '55000';
    end if;
    if exists (
      select 1 from public.questionnaire_submissions where questionnaire_id = form_id
    ) then
      raise exception 'El cuestionario ya tiene respuestas y no puede modificarse' using errcode = '55000';
    end if;
    update public.questionnaires set title = btrim(p_title),
      description = nullif(btrim(coalesce(p_description, '')), '') where id = form_id;
    delete from public.question_options where question_id in (
      select id from public.questions where questionnaire_id = form_id
    );
    delete from public.questions where questionnaire_id = form_id;
  end if;

  for q in select value from jsonb_array_elements(p_questions)
  loop
    q_position := q_position + 1;
    if jsonb_typeof(q) <> 'object'
      or coalesce(q->>'text', '') = ''
      or length(q->>'text') > 1000
      or jsonb_typeof(q->'category_id') <> 'number'
      or jsonb_typeof(q->'options') <> 'array'
      or jsonb_array_length(q->'options') not between 2 and 10
      or not exists (select 1 from public.diagnosis_categories where id = (q->>'category_id')::bigint and is_active) then
      raise exception 'Pregunta inválida: revisa texto, área y opciones' using errcode = '22023';
    end if;
    if exists (
      select 1 from jsonb_array_elements(q->'options') option_row
      where jsonb_typeof(option_row) <> 'object'
        or coalesce(option_row->>'text', '') = ''
        or length(option_row->>'text') > 300
        or (option_row->>'score') not in ('0', '1', '2')
    ) then
      raise exception 'Opción inválida: usa texto y puntaje 0, 1 o 2' using errcode = '22023';
    end if;
    insert into public.questions (questionnaire_id, category_id, question_text, question_type, is_required, position)
      values (form_id, (q->>'category_id')::bigint, btrim(q->>'text'), 'single_choice',
        coalesce((q->>'required')::boolean, true), q_position)
      returning id into q_id;
    option_position := 0;
    for opt in select value from jsonb_array_elements(q->'options')
    loop
      option_position := option_position + 1;
      insert into public.question_options (question_id, position, option_text, score)
        values (q_id, option_position, btrim(opt->>'text'), (opt->>'score')::integer);
    end loop;
  end loop;
  return form_id;
end;
$$;

create function public.saferise_admin_deactivate_questionnaire(p_questionnaire bigint)
returns boolean language plpgsql security definer set search_path = '' as $$
begin
  if not saferise_private.is_global_admin() then
    raise exception 'Acceso denegado' using errcode = '42501';
  end if;
  update public.questionnaires set is_active = false where id = p_questionnaire and is_active;
  return found;
end;
$$;

revoke all on function public.saferise_admin_save_category(bigint, text, boolean) from public, anon;
revoke all on function public.saferise_admin_save_questionnaire(bigint, text, text, jsonb) from public, anon;
revoke all on function public.saferise_admin_deactivate_questionnaire(bigint) from public, anon;
grant execute on function public.saferise_admin_save_category(bigint, text, boolean) to authenticated;
grant execute on function public.saferise_admin_save_questionnaire(bigint, text, text, jsonb) to authenticated;
grant execute on function public.saferise_admin_deactivate_questionnaire(bigint) to authenticated;
