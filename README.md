# SafeRise Web

SafeRise ayuda a mujeres en México a encontrar recursos de seguridad, desarrollo
profesional, emprendimiento e igualdad laboral.

## Ejecutar en local

1. Crea un entorno virtual con `python -m venv .venv`. En Windows, instala las dependencias con `.venv\Scripts\python -m pip install -r requirements.txt`.
2. Usa `.env.example` como referencia para completar tu `.env`. Configura `SUPABASE_URL` y usa la clave publicable del proyecto en `SUPABASE_KEY`. Genera `FLASK_SECRET_KEY` con `python -c "import secrets; print(secrets.token_hex(32))"`. En un despliegue HTTPS usa `SESSION_COOKIE_SECURE=1`.
3. Ejecuta `.venv\Scripts\python -m flask --app app run` y abre `http://127.0.0.1:5000`. Cuando caduque la sesión, vuelve a ingresar.

## Probar el recorrido

1. Crea una cuenta y confirma el correo si Supabase lo solicita. También puedes ingresar con una cuenta existente.
2. Responde el cuestionario. Elige «Es una prioridad para mí» en alguna área para ver el puntaje y una ruta recomendada. Si eliges «No por ahora» en todas, puedes explorar el catálogo.
3. Para probar el acceso institucional, usa un código vigente en **Membresía**. Se abrirá el catálogo, donde los recursos de la institución llevan la etiqueta **Institucional** si están publicados y la licencia está vigente.
4. Cierra sesión y vuelve a ingresar. **Mis rutas** muestra el último diagnóstico guardado.

## Estructura MVC

- `app.py` configura Flask y registra las rutas web.
- `saferise/models/` conecta con Supabase Auth y con las tablas `questionnaires`, `questions`, `question_options`, `assigned_routes`, `routes` y `resources`. El guardado llama a `submit_saferise_onboarding`, que calcula el diagnóstico y asigna rutas en la base de datos.
- `saferise/controllers/` recibe los formularios, administra la sesión y coordina las llamadas a los modelos.
- `saferise/views/` contiene las plantillas Jinja de registro, ingreso, cuestionario, diagnóstico, catálogo y membresía.

Las consultas autenticadas usan el token de la cuenta para que Supabase aplique
sus políticas de seguridad por fila. El flujo requiere el esquema y las
migraciones de SafeRise en el proyecto Supabase configurado.
