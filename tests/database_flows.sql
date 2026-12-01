-- Run as the project owner. The exception block rolls back all fixture rows.
do $test$
declare
  global_user uuid := gen_random_uuid();
  manager_user uuid := gen_random_uuid();
  member_user uuid := gen_random_uuid();
  regular_user uuid := gen_random_uuid();
  manager_email text := manager_user::text || '@example.invalid';
  first_org uuid;
  second_org uuid;
  route_id bigint;
  resource_id bigint;
  point_id bigint;
  member_access uuid;
  invitation text;
  blocked_invitation text;
  form_id bigint;
  form_scoring text;
  option_ids bigint[];
  test_diagnosis_id bigint;
  mixed_diagnosis_id bigint;
  zero_diagnosis_id bigint;
begin
  insert into auth.users (id, email, raw_user_meta_data) values
    (global_user, global_user::text || '@example.invalid', '{}'),
    (manager_user, manager_email, '{}'),
    (member_user, member_user::text || '@example.invalid', '{}'),
    (regular_user, regular_user::text || '@example.invalid', '{}');
  if (select count(*) from public.profiles where id in (global_user, manager_user, member_user, regular_user)) <> 4 then
    raise exception 'Auth signup did not create profiles';
  end if;
  insert into public.user_roles (user_id, role) values (global_user, 'admin');

  perform set_config('request.jwt.claim.sub', global_user::text, true);
  perform set_config('role', 'authenticated', true);
  perform public.saferise_admin_overview();
  insert into public.institutions (name, valid_from, valid_until, seat_limit)
    values ('SafeRise test A', now() - interval '1 day', now() + interval '5 days', 1)
    returning id into first_org;
  insert into public.institutions (name, valid_from, valid_until, seat_limit)
    values ('SafeRise test B', now() - interval '1 day', now() + interval '5 days', 2)
    returning id into second_org;
  if not public.saferise_admin_institution_assignment(first_org, manager_email, true) then
    raise exception 'Institution assignment failed';
  end if;
  insert into public.routes (category_id, title, description, published)
    select id, 'SafeRise test route', 'Test', true from public.diagnosis_categories
    order by id limit 1 returning id into route_id;
  insert into public.violet_points (name, address) values ('SafeRise test point', 'Test address')
    returning id into point_id;
  perform set_config('role', 'anon', true);
  if exists (select 1 from public.violet_points where id = point_id) then
    raise exception 'Unpublished location visible to the public';
  end if;

  perform set_config('role', 'authenticated', true);
  perform set_config('request.jwt.claim.sub', manager_user::text, true);
  begin
    perform public.create_saferise_invitation(second_org, now() + interval '1 day', 1);
    raise exception 'Manager accessed another institution';
  exception when insufficient_privilege then null;
  end;
  invitation := public.create_saferise_invitation(first_org, now() + interval '1 day', 2);
  blocked_invitation := public.create_saferise_invitation(first_org, now() + interval '1 day', 1);
  perform public.revoke_saferise_invitation(first_org, blocked_invitation);
  insert into public.resources (route_id, institution_id, title, kind, url, published)
    values (route_id, first_org, 'SafeRise test resource', 'guide', 'https://example.org', false)
    returning id into resource_id;
  update public.resources set title = 'SafeRise test resource edited' where id = resource_id;
  begin
    update public.resources set published = true where id = resource_id;
    raise exception 'Manager allowed to publish directly';
  exception when insufficient_privilege then null;
  end;

  perform set_config('request.jwt.claim.sub', member_user::text, true);
  begin
    perform public.redeem_saferise_invitation(blocked_invitation);
    raise exception 'Revoked invitation accepted';
  exception when invalid_parameter_value then null;
  end;
  if public.redeem_saferise_invitation(invitation) is distinct from first_org then
    raise exception 'Redemption did not return the institution';
  end if;
  if exists (select 1 from public.resources where id = resource_id) then
    raise exception 'Member can read an unpublished resource';
  end if;

  perform set_config('request.jwt.claim.sub', regular_user::text, true);
  begin
    perform public.redeem_saferise_invitation(invitation);
    raise exception 'License seat limit was ignored';
  exception when invalid_parameter_value then null;
  end;
  begin
    perform public.saferise_admin_overview();
    raise exception 'Non-admin can read the admin overview';
  exception when insufficient_privilege then null;
  end;
  select id, scoring_mode into strict form_id, form_scoring from public.questionnaires where is_active;
  select array_agg(o.id) into option_ids from public.questions q cross join lateral
    (select id from public.question_options where question_id = q.id order by score desc, position limit 1) o
    where q.questionnaire_id = form_id;
  test_diagnosis_id := public.submit_saferise_onboarding(form_id, option_ids);
  if not exists (select 1 from public.diagnoses where id = test_diagnosis_id and user_id = regular_user) then
    raise exception 'Diagnosis was not visible to its owner';
  end if;
  if form_scoring = 'normalized_100' then
    if (select count(*) from public.diagnosis_results d
        where d.diagnosis_id = test_diagnosis_id and d.score = 100 and d.priority = 'high') <> 4 then
      raise exception 'Maximum responses did not produce 100/100 in all four areas';
    end if;

    select array_agg(o.id) into option_ids from public.questions q
    join public.question_options o on o.question_id = q.id and o.score = 0
    where q.questionnaire_id = form_id;
    zero_diagnosis_id := public.submit_saferise_onboarding(form_id, option_ids);
    if (select count(*) from public.diagnosis_results d
        where d.diagnosis_id = zero_diagnosis_id and d.score = 0 and d.priority = 'low') <> 4
      or exists (select 1 from public.assigned_routes a where a.diagnosis_id = zero_diagnosis_id) then
      raise exception 'All-zero responses should have low priority and no assigned routes';
    end if;

    select array_agg(o.id) into option_ids from public.questions q
    join public.question_options o on o.question_id = q.id
    where q.questionnaire_id = form_id and o.score = case
      when q.position in (10, 11) then 2
      when q.position in (4, 7, 8, 9, 12) then 1
      else 0 end;
    mixed_diagnosis_id := public.submit_saferise_onboarding(form_id, option_ids);
    if (select array_agg(d.score order by d.score) from public.diagnosis_results d
        where d.diagnosis_id = mixed_diagnosis_id) is distinct from array[0,17,50,83]
      or (select array_agg(d.priority order by d.score) from public.diagnosis_results d
          where d.diagnosis_id = mixed_diagnosis_id) is distinct from array['low','low','medium','high'] then
      raise exception 'Mixed responses should produce the normalized scores 0, 17, 50 and 83';
    end if;
    if exists (
      select 1 from public.assigned_routes a join public.routes r on r.id = a.route_id
      join public.diagnosis_results d on d.category_id = r.category_id and d.diagnosis_id = a.diagnosis_id
      where a.diagnosis_id = mixed_diagnosis_id and d.priority = 'low'
    ) then
      raise exception 'Low-priority area was assigned a route';
    end if;
    if not exists (
      select 1 from public.assigned_routes a join public.routes r on r.id = a.route_id
      join public.diagnosis_categories c on c.id = r.category_id
      where a.diagnosis_id = mixed_diagnosis_id and c.name = 'Emprendimiento' and r.recommendation_band = 'medium'
    ) or not exists (
      select 1 from public.assigned_routes a join public.routes r on r.id = a.route_id
      join public.diagnosis_categories c on c.id = r.category_id
      where a.diagnosis_id = test_diagnosis_id and c.name = 'Emprendimiento' and r.recommendation_band = 'high'
    ) or exists (
      select 1 from public.assigned_routes a join public.routes r on r.id = a.route_id
      join public.diagnosis_results d on d.category_id = r.category_id and d.diagnosis_id = a.diagnosis_id
      where a.diagnosis_id = mixed_diagnosis_id
        and ((d.priority = 'medium' and r.recommendation_band = 'high')
          or (d.priority = 'high' and r.recommendation_band = 'medium'))
    ) then
      raise exception 'Medium and high priorities must select different recommendations';
    end if;
  end if;
  insert into public.user_completed_routes (route_id) values (route_id);

  perform set_config('request.jwt.claim.sub', global_user::text, true);
  update public.resources set published = true where id = resource_id;
  update public.violet_points set published = true where id = point_id;
  if not public.saferise_admin_activate_questionnaire(form_id) then
    raise exception 'Questionnaire activation failed';
  end if;
  if not exists (select 1 from public.saferise_admin_events where entity = 'resources' and entity_id = resource_id::text) then
    raise exception 'Publication missing from audit log';
  end if;

  perform set_config('request.jwt.claim.sub', member_user::text, true);
  if not exists (select 1 from public.resources where id = resource_id) then
    raise exception 'Published resource missing from member catalog';
  end if;
  insert into public.user_saved_resources (resource_id) values (resource_id) on conflict do nothing;
  if exists (select 1 from public.diagnoses where id = test_diagnosis_id)
    or exists (select 1 from public.user_completed_routes where user_id = regular_user) then
    raise exception 'Another account can access private progress';
  end if;

  perform set_config('request.jwt.claim.sub', global_user::text, true);
  update public.institutions set enabled = false where id = first_org;
  perform set_config('request.jwt.claim.sub', member_user::text, true);
  if exists (select 1 from public.resources where id = resource_id) then
    raise exception 'Disabled institution still grants access';
  end if;
  perform set_config('request.jwt.claim.sub', global_user::text, true);
  update public.institutions set enabled = true where id = first_org;

  perform set_config('request.jwt.claim.sub', manager_user::text, true);
  select membership_id into strict member_access from public.saferise_institution_access(first_org)
    where revoked_at is null;
  perform public.revoke_saferise_membership(first_org, member_access);
  perform set_config('request.jwt.claim.sub', member_user::text, true);
  if exists (select 1 from public.resources where id = resource_id) then
    raise exception 'Revoked member can still access institutional resources';
  end if;
  perform set_config('role', 'anon', true);
  if not exists (select 1 from public.violet_points where id = point_id) then
    raise exception 'Published location missing from public directory';
  end if;

  raise sqlstate 'ZX001';
exception when sqlstate 'ZX001' then null;
end;
$test$;

select 'Four roles verified; test rows rolled back.' as result;
