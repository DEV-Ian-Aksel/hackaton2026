# SafeRise Web

SafeRise ayuda a mujeres en México a encontrar recursos de seguridad, desarrollo
profesional, emprendimiento e igualdad laboral.

## Ejecutar en local

1. Crea un entorno virtual con `python -m venv .venv`. En Windows, instala las dependencias con `.venv\Scripts\python -m pip install -r requirements.txt`.
2. Usa `.env.example` como referencia para completar tu `.env`. Configura `SUPABASE_URL` y usa la clave publicable del proyecto en `SUPABASE_KEY`. Genera `FLASK_SECRET_KEY` con `python -c "import secrets; print(secrets.token_hex(32))"`. En un despliegue HTTPS usa `SESSION_COOKIE_SECURE=1`.
3. Ejecuta `.venv\Scripts\python -m flask --app app run --reload` y abre la dirección que imprime Flask. Si el puerto 5000 sigue sirviendo una instancia anterior, detén esa instancia desde su terminal o agrega `--port 53471` al comando para usar otro puerto. Cuando caduque la sesión, vuelve a ingresar.

## Probar el recorrido

1. Crea una cuenta y confirma el correo si Supabase lo solicita. También puedes ingresar con una cuenta existente.
2. Desde **Rutas e inicio**, abre **Diagnóstico**. Elige «Es una prioridad para mí» en alguna área para ver el puntaje y una ruta recomendada. Si eliges «No por ahora» en todas, puedes explorar el catálogo.
3. Para probar el acceso institucional, usa un código vigente en **Membresía**. Se abrirá el panel institucional con las rutas del diagnóstico y los recursos publicados de la institución. Si tienes varias membresías vigentes, puedes elegir la institución en el panel.
4. En **Mi perfil y resultados**, puedes editar tu nombre o seudónimo y consultar tu último diagnóstico guardado. Puedes cerrar sesión desde esa pantalla.

## Estructura MVC

`app.py` configura Flask y registra un blueprint por perfil. Las vistas están en `views/`, los controladores en `controllers/` y los modelos en `models/`. Dentro de cada una hay una carpeta por perfil:

- `usuario` es el usuario normal: cuestionario, diagnóstico, catálogo y membresía.
- `usuario_organizacion` es el usuario de una organización. Arranca en `/usuario-organizacion`.
- `administrador_organizacion` administra invitaciones, accesos, borradores de recursos y la consulta de la licencia. Abre `/administrador-organizacion/` con una cuenta de Supabase asignada en `institution_admins`. Los vencimientos de invitación se ingresan en UTC.
- `administrador` gestiona instituciones, asignaciones, el catálogo, Puntos Violeta y el cuestionario. Abre `/administrador/` con una cuenta que tenga el rol `admin` en Supabase.

El ingreso, el registro, la sesión y Supabase quedan en la raíz de esas carpetas porque los usan todos los perfiles. El guardado del cuestionario llama a `submit_saferise_onboarding`, que calcula el diagnóstico y asigna rutas en la base de datos.

Las consultas autenticadas usan el token de la cuenta para que Supabase aplique
sus políticas de seguridad por fila. El flujo requiere el esquema y las
migraciones de SafeRise en el proyecto Supabase configurado.
El panel institucional requiere una membresía no revocada y una institución
habilitada cuya licencia esté vigente. Las notificaciones aún no están implementadas.
