alter table public.questionnaires
  add column scoring_mode text not null default 'legacy_points'
  check (scoring_mode in ('legacy_points', 'normalized_100'));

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
      and ((scoring = 'legacy_points' and d.score > 0) or d.priority in ('medium', 'high'));
  return diagnosis;
end;
$$;

do $seed$
declare
  form_id bigint;
  question_count integer;
begin
  insert into public.questionnaires (title, version, description, is_active, scoring_mode)
    values ('Bienvenida a SafeRise', 2,
      'Elige en qué temas te gustaría recibir orientación. Tus respuestas sirven para sugerirte recursos.',
      false, 'normalized_100')
    returning id into form_id;

  with prompts(position, category, question) as (values
    (1, 'Seguridad personal y digital', '¿Te gustaría revisar la privacidad y el acceso a tus cuentas de correo o redes sociales?'),
    (2, 'Seguridad personal y digital', '¿Te ayudaría aprender a detectar mensajes, enlaces u ofertas engañosas por internet?'),
    (3, 'Seguridad personal y digital', '¿Te serviría ubicar servicios en Tulancingo o Hidalgo a los que puedas acudir si necesitas apoyo?'),
    (4, 'Networking y desarrollo profesional', '¿Te ayudaría preparar tu currículum, una entrevista o una presentación de tu experiencia?'),
    (5, 'Networking y desarrollo profesional', '¿Te gustaría encontrar vacantes, ferias de empleo o espacios para conocer a otras personas de tu área?'),
    (6, 'Networking y desarrollo profesional', '¿Te interesa explorar cursos o habilidades para cambiar de área, retomar el trabajo o avanzar en tu empleo?'),
    (7, 'Emprendimiento', '¿Te gustaría definir qué vender y a quién ofrecer tu producto o servicio?'),
    (8, 'Emprendimiento', '¿Te ayudaría calcular costos, fijar precios o llevar un registro sencillo de ingresos y gastos?'),
    (9, 'Emprendimiento', '¿Te interesa conocer los trámites y la capacitación disponibles para iniciar o formalizar un negocio?'),
    (10, 'Igualdad laboral', '¿Te gustaría entender mejor lo que puedes revisar en un contrato, un recibo de nómina o tus prestaciones?'),
    (11, 'Igualdad laboral', '¿Te serviría conocer opciones de orientación ante trato desigual, discriminación o acoso en el trabajo?'),
    (12, 'Igualdad laboral', '¿Te ayudaría saber dónde pedir asesoría si tienes dudas sobre un pago pendiente o el fin de una relación de trabajo?')
  ), inserted as (
    insert into public.questions (questionnaire_id, category_id, question_text, question_type, is_required, position)
    select form_id, c.id, p.question, 'single_choice', true, p.position
    from prompts p join public.diagnosis_categories c on c.name = p.category
    returning id
  )
  insert into public.question_options (question_id, position, option_text, score)
    select inserted.id, options.position, options.label, options.score
    from inserted cross join (values
      (1, 'No por ahora', 0), (2, 'Me gustaría explorarlo', 1), (3, 'Quiero orientación pronto', 2)
    ) options(position, label, score);

  select count(*) into question_count from public.questions where questionnaire_id = form_id;
  if question_count <> 12 then
    raise exception 'El cuestionario requiere las cuatro áreas originales y 12 preguntas';
  end if;
  update public.questionnaires set is_active = false where is_active;
  update public.questionnaires set is_active = true where id = form_id;
end;
$seed$;

-- Keep route and resource IDs so existing recommendations and bookmarks still resolve.
update public.routes r set title = data.title, description = data.description
from (values
  ('Fortalece tu seguridad personal y digital', 'Protege tus cuentas y encuentra apoyo en Tulancingo', 'Revisa la privacidad de tus cuentas, reconoce mensajes fraudulentos y ubica servicios de apoyo en Tulancingo e Hidalgo.'),
  ('Amplía tu red y prepárate para crecer', 'Prepara tu búsqueda de empleo', 'Encuentra vacantes y ferias, y consulta los talleres del Servicio Nacional de Empleo para preparar tu postulación.'),
  ('Da el siguiente paso con tu emprendimiento', 'Organiza y formaliza tu emprendimiento', 'Explora cursos para definir tu oferta, calcular costos y mejorar tus ventas. Consulta la orientación del SAT si quieres formalizar tu actividad.'),
  ('Conoce tus derechos y opciones laborales', 'Entiende tus derechos laborales y busca asesoría', 'Consulta orientación sobre prestaciones, trato desigual y conflictos laborales. Encuentra dónde solicitar asesoría o información sobre conciliación.')
) data(old_title, title, description)
where r.title = data.old_title;

update public.resources r set title = data.title, url = data.url
from (values
  ('Recomendaciones de ciberseguridad de CERT-MX', 'CERT-MX · Guía de ciberseguridad', 'https://www.gob.mx/gncertmx/documentos/instructivo-de-ciberseguridad'),
  ('Portal del Empleo', 'Servicio Nacional de Empleo · Busca vacantes', 'https://empleo.gob.mx/'),
  ('Capacitación de Nacional Financiera', 'NAFIN · Cursos de capacitación empresarial', 'https://www.nafintecapacita.com/portal/lista-cursos.html'),
  ('Servicios de asesoría y conciliación de PROFEDET', 'PROFEDET · Asesoría laboral gratuita', 'https://www.gob.mx/profedet/es/articulos/conoce-nuestros-servicios')
) data(old_title, title, url)
where r.title = data.old_title and r.institution_id is null;

insert into public.resources (route_id, title, kind, url, published)
select r.id, data.title, data.kind, data.url, true
from (values
  ('Protege tus cuentas y encuentra apoyo en Tulancingo', 'Tulancingo · Atención y canalización para mujeres', 'support', 'https://rmtys.tulancingo.gob.mx/190/detalles'),
  ('Protege tus cuentas y encuentra apoyo en Tulancingo', 'Instituto Hidalguense de las Mujeres · Servicios de orientación', 'support', 'https://mujeres.hidalgo.gob.mx/'),
  ('Prepara tu búsqueda de empleo', 'Servicio Nacional de Empleo · Orientación y talleres', 'training', 'https://empleo.gob.mx/static/servicios-intermediacion-laboral.html'),
  ('Prepara tu búsqueda de empleo', 'Servicio Nacional de Empleo · Ferias de empleo', 'opportunity', 'https://ferias.empleo.gob.mx/home'),
  ('Organiza y formaliza tu emprendimiento', 'SAT · Orientación sobre el RFC para emprender', 'guide', 'https://wwwmat.sat.gob.mx/cs/Satellite?c=ConsultaOrient&childpagename=SatTyR%2FConsultaOrient%2FLandingConsultaOrientacion&cid=1462228509789&packedargs=d%3DTouch&pagename=TySWrapper'),
  ('Organiza y formaliza tu emprendimiento', 'Tulancingo · Capacitación en centros comunitarios', 'training', 'https://tulancingo.gob.mx/noticias/en-tulancingo-preven-convertir-habilidades-en-oportunidades-de-ingresos-a-traves-de-cursos/'),
  ('Entiende tus derechos laborales y busca asesoría', 'PROFEDET · Preguntas frecuentes sobre derechos laborales', 'guide', 'https://www.profedet.gob.mx/profedet/micrositio/index.php/preguntas-frecuentes'),
  ('Entiende tus derechos laborales y busca asesoría', 'Centro Federal Laboral · Portal de conciliación', 'support', 'https://conciliacion.centrolaboral.gob.mx/')
) data(route_title, title, kind, url)
join public.routes r on r.title = data.route_title
where not exists (
  select 1 from public.resources existing
  where existing.route_id = r.id and existing.institution_id is null and existing.url = data.url
);

update public.resources r set
  title = case r.title
    when 'Directorio de apoyo · Ejemplo' then 'Tulancingo · Directorio municipal de atención'
    else 'Tulancingo · Atención a mujeres en situación de violencia'
  end,
  url = case r.title
    when 'Directorio de apoyo · Ejemplo' then 'https://tulancingo.gob.mx/directorio-2024-2027/'
    else r.url
  end
from public.institutions i
where i.id = r.institution_id and i.name = 'SafeRise · Organización Demo'
  and r.title in ('Directorio de apoyo · Ejemplo', 'Orientación municipal · Borrador de ejemplo');
