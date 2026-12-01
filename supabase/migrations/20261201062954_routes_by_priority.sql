alter table public.routes
  add column recommendation_band text not null default 'any'
  check (recommendation_band in ('any', 'medium', 'high'));

update public.routes set recommendation_band = 'medium'
where title in (
  'Protege tus cuentas y encuentra apoyo en Tulancingo',
  'Prepara tu búsqueda de empleo',
  'Organiza y formaliza tu emprendimiento',
  'Entiende tus derechos laborales y busca asesoría'
);

with routes_to_add(category, title, description) as (values
  ('Seguridad personal y digital', 'Refuerza el acceso a tus cuentas y busca apoyo local', 'Consulta cómo responder ante la suplantación de identidad y ubica un servicio de orientación en Tulancingo.'),
  ('Networking y desarrollo profesional', 'Postúlate a vacantes y prepara tu entrevista', 'Busca vacantes por oficio o ubicación y revisa talleres o cursos del Servicio Nacional de Empleo para preparar tu postulación.'),
  ('Emprendimiento', 'Calcula tus costos y prepara la formalización', 'Consulta cursos sobre costos y ventas, y revisa la orientación del SAT para personas que quieren formalizar un negocio.'),
  ('Igualdad laboral', 'Solicita orientación laboral y revisa la conciliación', 'Consulta los servicios gratuitos de PROFEDET y ubica el portal oficial de conciliación laboral para conocer el procedimiento.')
), added_routes as (
  insert into public.routes (category_id, title, description, published, recommendation_band)
  select c.id, r.title, r.description, true, 'high'
  from routes_to_add r join public.diagnosis_categories c on c.name = r.category
  returning id, title
)
insert into public.resources (route_id, title, kind, url, published)
select r.id, data.title, data.kind, data.url, true
from (values
  ('Refuerza el acceso a tus cuentas y busca apoyo local', 'CERT-MX · Recomendaciones sobre suplantación de identidad', 'guide', 'https://www.gob.mx/gncertmx/articulos/suplantacion-de-identidad-264141'),
  ('Refuerza el acceso a tus cuentas y busca apoyo local', 'Tulancingo · Atención y canalización para mujeres', 'support', 'https://rmtys.tulancingo.gob.mx/190/detalles'),
  ('Postúlate a vacantes y prepara tu entrevista', 'Servicio Nacional de Empleo · Busca vacantes', 'opportunity', 'https://www.empleo.gob.mx/resultados-ss'),
  ('Postúlate a vacantes y prepara tu entrevista', 'Servicio Nacional de Empleo · Capacitación para el empleo', 'training', 'https://www.empleo.gob.mx/capacitate-empleo'),
  ('Calcula tus costos y prepara la formalización', 'NAFIN · Cursos de costos y ventas', 'training', 'https://www.nafintecapacita.com/portal/lista-cursos.html'),
  ('Calcula tus costos y prepara la formalización', 'SAT · Orientación sobre el RFC para emprender', 'guide', 'https://wwwmat.sat.gob.mx/cs/Satellite?c=ConsultaOrient&childpagename=SatTyR%2FConsultaOrient%2FLandingConsultaOrientacion&cid=1462228509789&packedargs=d%3DTouch&pagename=TySWrapper'),
  ('Solicita orientación laboral y revisa la conciliación', 'PROFEDET · Asesoría laboral gratuita', 'support', 'https://www.gob.mx/profedet/es/articulos/conoce-nuestros-servicios'),
  ('Solicita orientación laboral y revisa la conciliación', 'Centro Federal Laboral · Portal de conciliación', 'support', 'https://conciliacion.centrolaboral.gob.mx/')
) data(route_title, title, kind, url)
join added_routes r on r.title = data.route_title;

create or replace function saferise_private.submit_onboarding(p_questionnaire bigint, p_option_ids bigint[])
returns bigint language plpgsql security definer set search_path = '' as $$
declare
  caller uuid := auth.uid();
  scoring text;
  submission bigint;
  diagnosis bigint;
begin
  if caller is null then
    raise exception 'Inicia sesión' using errcode = '42501';
  end if;

  select scoring_mode into scoring from public.questionnaires
    where id = p_questionnaire and is_active for share;
  if scoring is null or coalesce(cardinality(p_option_ids), 0) = 0 then
    raise exception 'Cuestionario o respuestas inválidas' using errcode = '22023';
  end if;

  if exists (
    select 1 from unnest(p_option_ids) as picked(option_id)
    left join public.question_options o on o.id = picked.option_id
    left join public.questions q on q.id = o.question_id
    where q.questionnaire_id is distinct from p_questionnaire
      or q.question_type is distinct from 'single_choice'
      or (scoring = 'normalized_100' and (q.category_id is null or o.score not between 0 and 2))
  ) or exists (
    select 1 from public.question_options o join unnest(p_option_ids) as picked(option_id) on o.id = picked.option_id
    group by o.question_id having count(*) > 1
  ) or exists (
    select 1 from public.questions q where q.questionnaire_id = p_questionnaire and q.is_required
      and not exists (select 1 from public.question_options o where o.question_id = q.id and o.id = any(p_option_ids))
  ) then
    raise exception 'Responde todas las preguntas obligatorias con una opción válida' using errcode = '22023';
  end if;

  insert into public.questionnaire_submissions (user_id, questionnaire_id, status, completed_at)
    values (caller, p_questionnaire, 'completed', now()) returning id into submission;
  insert into public.answers (submission_id, question_id, option_id)
    select submission, question_id, id from public.question_options where id = any(p_option_ids);
  insert into public.diagnoses (user_id, submission_id, engine_version, diagnosis_summary)
    values (
      caller, submission,
      case when scoring = 'normalized_100' then 'saferise-v2' else 'saferise-v1' end,
      'Perfil de necesidades según tus respuestas'
    ) returning id into diagnosis;

  with totals as (
    select q.category_id,
      case when scoring = 'normalized_100' then round(50 * avg(o.score)) else sum(o.score) end as score
    from public.question_options o join public.questions q on q.id = o.question_id
    where o.id = any(p_option_ids) and q.category_id is not null
    group by q.category_id
  )
  insert into public.diagnosis_results (diagnosis_id, category_id, score, priority)
    select diagnosis, category_id, score,
      case
        when scoring = 'normalized_100' and score >= 75 then 'high'
        when scoring = 'normalized_100' and score >= 25 then 'medium'
        when scoring = 'legacy_points' and score >= 2 then 'high'
        when scoring = 'legacy_points' and score = 1 then 'medium'
        else 'low'
      end
    from totals;

  insert into public.assigned_routes (diagnosis_id, route_id)
    select diagnosis, r.id from public.routes r
    join public.diagnosis_results d on d.category_id = r.category_id
    where d.diagnosis_id = diagnosis and r.published
      and case
        when scoring = 'legacy_points' then d.score > 0 and r.recommendation_band <> 'high'
        when d.priority = 'medium' then r.recommendation_band in ('any', 'medium')
        when d.priority = 'high' then
          r.recommendation_band in ('any', 'high') or (
            r.recommendation_band = 'medium' and not exists (
              select 1 from public.routes focused
              where focused.category_id = r.category_id and focused.published
                and focused.recommendation_band = 'high'
            )
          )
        else false
      end;
  return diagnosis;
end;
$$;
