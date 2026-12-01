# SafeRise Web

SafeRise ayuda a mujeres en México a encontrar recursos de seguridad, desarrollo
profesional, emprendimiento e igualdad laboral.

## Ejecutar en local

Necesitas Python 3.12 o 3.13 y acceso al proyecto Supabase de SafeRise. Desde la raíz del repositorio, en PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
```

En macOS o Linux usa `.venv/bin/python` y `cp .env.example .env`. Si ya tienes un `.env`, conserva el archivo y revisa sus valores.

| Variable | Valor |
| --- | --- |
| `SUPABASE_URL` | URL que muestra **Connect** en el proyecto de Supabase. |
| `SUPABASE_KEY` | Clave publicable del proyecto. La app usa el token de cada cuenta para aplicar permisos por fila. |
| `FLASK_SECRET_KEY` | Cadena aleatoria generada con el comando anterior. Conserva la misma entre reinicios. |
| `SESSION_COOKIE_SECURE` | `0` para HTTP local y `1` para un despliegue HTTPS. |

Guarda las credenciales en `.env`. Usa la clave **publishable**, ya que las claves `service_role` y `secret` tienen acceso elevado. [Claves de Supabase](https://supabase.com/docs/guides/getting-started/api-keys)

```powershell
.venv\Scripts\python -m flask --app app run --reload --port 5000
```

Abre `http://127.0.0.1:5000`. Si hay otro proceso en ese puerto, cambia `--port` y abre la URL que imprime Flask. [CLI de Flask](https://flask.palletsprojects.com/en/stable/cli/)

### Preparar Supabase

- **Proyecto existente.** Pide al equipo la URL y la clave publicable del entorno de pruebas. El proyecto necesita el esquema base de SafeRise, sus funciones de diagnóstico e invitaciones y las migraciones de este repositorio. Comprueba que tenga un cuestionario activo con preguntas y opciones, categorías y al menos una ruta publicada. [Migraciones de Supabase](https://supabase.com/docs/guides/deployment/database-migrations)
- **Proyecto nuevo.** Las migraciones de este repositorio amplían un esquema existente. Para arrancar desde cero, pide al equipo una copia del esquema base y del contenido de prueba, incluidas las funciones de `saferise_private` y el disparador de perfiles de Auth. Restaura primero ese esquema y respeta el historial de migraciones de la copia. [Respaldo y restauración con Supabase CLI](https://supabase.com/docs/guides/platform/migrating-within-supabase/backup-restore)
- **Registro por correo.** Si está activada la confirmación de correo, el enlace usa el **Site URL** configurado en Auth. Para entregar correos a usuarias ajenas al equipo de Supabase, configura un SMTP propio. Para una prueba con cuentas ya confirmadas, este paso se puede omitir. [URLs de Auth](https://supabase.com/docs/guides/auth/redirect-urls) · [SMTP personalizado](https://supabase.com/docs/guides/auth/auth-smtp)
- **Primer administrador general.** La cuenta debe existir en **Authentication → Users**. El responsable del proyecto agrega a `public.user_roles` una fila con el UUID exacto de esa cuenta en `user_id` y `admin` en `role`. Los accesos institucionales posteriores se asignan desde SafeRise. [Usuarios de Supabase Auth](https://supabase.com/docs/guides/auth/users)

## Probar los cuatro roles

Para grabar el flujo completo, sigue el [guion de video paso a paso](docs/guion-video-flujo-completo.md).

| Rol y entrada | Recorrido |
| --- | --- |
| Administrador general · `/administrador/ingresar` | Crea una institución y fija cupo y vigencia. Abre la institución para asignar el correo de una cuenta existente. Gestiona rutas y recursos, consulta o activa un cuestionario existente y verifica los cambios en **Auditoría**. Un Punto Violeta publicado aparece en `/apoyo`. |
| Administrador de organización · `/administrador-organizacion/ingresar` | Entra con la cuenta asignada. Genera un código dentro de la vigencia de la licencia y cópialo antes de salir de la pantalla. Propón un recurso y edita su borrador. El administrador general puede publicarlo. Prueba revocar un segundo código sin canjear y revocar un acceso existente. |
| Usuaria normal · `/ingresar` o `/registro` | Completa el diagnóstico. Revisa resultados e historial, busca en el catálogo, guarda y quita recursos, marca y desmarca rutas, edita el perfil y cambia la contraseña. |
| Usuaria de organización · `/membresia` y `/usuario-organizacion/` | Con la cuenta normal, canjea el código vigente. Confirma que abra la organización correcta y que muestre solo sus recursos publicados. Si tienes varias membresías, cambia de institución con el selector. Comprueba que el acceso revocado o vencido desaparezca. |

Usa cuentas distintas para cada prueba de acceso y datos ficticios. Las horas de las licencias y de las invitaciones se capturan en UTC.

### Puntaje del diagnóstico

La versión 2 tiene 12 preguntas, tres por área. Las respuestas valen 0, 1 o 2. SafeRise multiplica por 50 el promedio del área y redondea a un entero sobre 100.

| Puntaje | Prioridad | Resultado |
| --- | --- | --- |
| 0 a 24 | Baja | El área queda en el perfil y sus recursos siguen disponibles en el catálogo. |
| 25 a 74 | Media | SafeRise recomienda rutas introductorias del área. |
| 75 a 100 | Alta | SafeRise recomienda rutas con acciones concretas. Si el área no tiene una ruta publicada para prioridad alta, muestra la introductoria. |

El puntaje refleja el interés que la usuaria expresó en recibir orientación. Las recomendaciones aparecen en orden de puntaje, de mayor a menor. El catálogo ofrece todas las rutas publicadas. Los resultados existentes conservan sus rutas asignadas y su escala original.

### Pruebas automatizadas

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

Las pruebas de Flask simulan las respuestas de Supabase. Para verificar los permisos y funciones reales, ejecuta [tests/database_flows.sql](tests/database_flows.sql) en el SQL Editor de Supabase con la cuenta responsable del proyecto. Usa el entorno de pruebas. El script crea cuatro identidades temporales y revierte las filas al finalizar. [SQL Editor de Supabase](https://supabase.com/docs/guides/database/overview)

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
El panel institucional requiere una membresía no revocada y una licencia habilitada y vigente. En **Membresía** puedes ver la fecha de vencimiento. El menú de la usuaria conserva la institución seleccionada al volver desde **Catálogo**, **Mi lista** o **Perfil**.
