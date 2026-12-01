# Guion de video para probar SafeRise de principio a fin

Graba en este orden para mostrar cómo se relacionan los cuatro roles. El administrador general revisa la versión activa y la licencia. La administradora institucional propone un recurso y genera una invitación. La usuaria completa el diagnóstico, canjea el código y consulta el recurso publicado.

## Antes de grabar

1. Usa el despliegue del equipo o arranca Flask con `.venv\Scripts\python -m flask --app app run --reload --port 5000` y abre `http://127.0.0.1:5000`. [Instalación y configuración de SafeRise](../README.md#ejecutar-en-local)
2. Usa perfiles de navegador separados o cierra sesión al cambiar de rol. Introduce las contraseñas y copia los códigos fuera de cámara. Pide al equipo las credenciales que ya tiene.
3. Comprueba que **Organización Demo** tenga una licencia vigente, cupo disponible y una administradora asignada. La usuaria normal debe empezar sin membresía vigente para mostrar el cambio de panel. Deja un recurso en borrador para grabar su publicación.
4. Si vas a completar el registro, prepara un correo de prueba al que tengas acceso. Con la confirmación de Supabase activada, abre el enlace fuera de cámara. Si el correo aún no está configurado, muestra el formulario y sigue con la cuenta demo ya confirmada. [Correo de Supabase Auth](https://supabase.com/docs/guides/auth/auth-smtp)

| Perfil | Entrada | Cuenta |
| --- | --- | --- |
| Administración general | `/administrador/ingresar` | Cuenta autorizada por el equipo |
| Administración institucional | `/administrador-organizacion/ingresar` | `saferise-demo-organizacion@example.invalid` |
| Usuaria normal | `/ingresar` | `saferise-demo-usuaria@example.invalid` |
| Usuaria institucional | `/usuario-organizacion/` después de canjear | La misma usuaria. Para una toma de respaldo, entra por `/ingresar` con `saferise-demo-miembro@example.invalid`. |

## 1 Portada pública y registro

1. Abre `/` con la sesión cerrada. Muestra la portada, el logo y las opciones **Crear cuenta** e **Iniciar sesión**.
2. Abre **Consultar la red de apoyo** y muestra los enlaces a los servicios de orientación de Tulancingo e Hidalgo. [Atención municipal en Tulancingo](https://rmtys.tulancingo.gob.mx/190/detalles) · [Instituto Hidalguense de las Mujeres](https://mujeres.hidalgo.gob.mx/)
3. Abre **Crear cuenta** y muestra los campos del registro. Si completas el alta y puedes confirmar el correo, también puedes usar esa cuenta para el recorrido normal.

## 2 Administración general e institución

1. Entra en `/administrador/ingresar` y muestra el **Panel general**. Los totales corresponden a los registros de la base en ese momento.
2. En **Instituciones**, despliega **SafeRise · Organización Demo**. Revisa el cupo, la vigencia y los controles de asignación. Si quieres grabar un alta, crea una institución identificada como demo en el entorno de pruebas y asigna el correo de la administradora institucional. Selecciona esa institución en las tomas siguientes.
3. En **Cuestionario**, despliega **Bienvenida a SafeRise**, versión 2. Muestra que está activa y que cada pregunta ofrece tres respuestas. En **Rutas y recursos**, muestra el catálogo y dónde se revisan los borradores. Reserva esta pantalla para el paso 5.

## 3 Usuaria normal y diagnóstico

1. Entra en `/ingresar` con la usuaria normal. Abre **Diagnóstico** y responde las 12 preguntas. **0** corresponde a «No por ahora», **1** a «Me gustaría explorarlo» y **2** a «Quiero orientación pronto».

| Área | Respuestas en orden | Resultado esperado |
| --- | --- | --- |
| Seguridad personal y digital | 1, 0, 0 | 17/100 · Baja |
| Networking y desarrollo profesional | 2, 2, 1 | 83/100 · Alta |
| Emprendimiento | 0, 0, 0 | 0/100 · Baja |
| Igualdad laboral | 1, 1, 1 | 50/100 · Media |

2. Pulsa **Ver resultados**. Debe aparecer primero **Postúlate a vacantes y prepara tu entrevista** por los 83 puntos de empleo. Después aparece **Entiende tus derechos laborales y busca asesoría**, la ruta introductoria de igualdad laboral con 50 puntos. Si repites el diagnóstico y respondes **1, 1, 1** en empleo, su puntaje baja a 50 y cambia a **Prepara tu búsqueda de empleo**.
3. En **Catálogo**, busca «empleo» o filtra por área. Abre un enlace oficial, pulsa **Guardar** y comprueba que aparezca en **Mi lista**. Marca una ruta como completada y muestra cómo desmarcarla. Desde **Mi lista** también puedes quitar un recurso guardado.
4. En **Perfil**, guarda un seudónimo ficticio y abre el resultado. **Diagnósticos anteriores** aparece cuando hay al menos dos. Si incluyes **Cambiar contraseña**, hazlo con una cuenta prescindible, fuera de cámara, y verifica que SafeRise pida volver a ingresar.

## 4 Administración institucional e invitación

1. Entra en `/administrador-organizacion/ingresar` con la administradora demo. Si tiene varias instituciones, elige la que estás usando para el video. En el menú lateral abre **Licencia** y después **Accesos de miembros** para anotar los identificadores actuales.
2. Abre **Invitaciones**. En **Crear invitación**, elige un vencimiento futuro dentro de la vigencia de la licencia y escribe **1** en **Número de usos**. El formulario usa UTC. Pulsa **Generar código** y cópialo antes de volver a invitaciones. El código se muestra al generarlo.
3. En **Recursos institucionales**, abre **Editar borrador** en el recurso de orientación municipal y guarda un cambio de título. Para grabar la creación desde cero, pulsa **Proponer recurso**, selecciona una ruta publicada y usa un enlace oficial. [Atención municipal en Tulancingo](https://rmtys.tulancingo.gob.mx/190/detalles)
4. Para mostrar **Revocar invitación**, genera un segundo código y revoca ese. Reserva el primero para la toma del canje.

## 5 Publicación y auditoría

1. Vuelve a la sesión de administración general. En **Rutas y recursos**, localiza el borrador por título e institución, pulsa **Publicar** y comprueba que el estado cambie a **Publicado**.
2. Abre **Auditoría** y muestra el cambio del recurso. Para cubrir **Puntos Violeta**, muestra el formulario o guarda un borrador en el entorno de pruebas. Publica ubicaciones con dirección y horario verificados. Los puntos publicados aparecen en `/apoyo`.

## 6 Canje y panel de la usuaria institucional

1. Vuelve a la sesión de la usuaria normal. Abre **Membresías** desde su perfil o visita `/membresia`. Pega el primer código y pulsa **Canjear código**.
2. Confirma que SafeRise abra `/usuario-organizacion/` en la institución que emitió el código. Muestra la licencia, el diagnóstico que acabas de completar y el recurso publicado en **Recursos de mi institución**.
3. Muestra la fecha en **Membresía** y abre **Mi lista** desde el menú. Si la cuenta tiene varias membresías vigentes, muestra el selector de institución.
4. En la sesión de administración institucional, abre **Accesos de miembros**. Debe aparecer una fila nueva. Identifícala comparando los accesos del paso 4. Para mostrar la pérdida de acceso, pulsa **Revocar** y luego **Confirmar** sobre esa fila. Actualiza la pantalla de la usuaria. Si conserva otra membresía vigente, podrá seguir usando la otra institución.
5. Pulsa **Cerrar sesión** y muestra la vuelta a la portada. Abre de nuevo `/usuario-organizacion/` para comprobar que pide iniciar sesión.

## Repetir la toma

- Genera un código nuevo para cada toma de canje. Para repetir el alta, revoca únicamente el acceso creado durante el video o usa otra cuenta demo sin esa membresía.
- Devuelve a **Borrador** el recurso que publicaste durante la grabación. Conserva el recurso base publicado y la membresía de la cuenta institucional de respaldo.
- Desde **Mi lista** puedes quitar recursos y desmarcar rutas. Las respuestas nuevas quedan como diagnósticos separados en el historial.

## Contenido que aparece en el video

La portada activa usa el logo y los archivos de imagen locales de SafeRise. Las fotos de portada y catálogo son ilustrativas. El catálogo general tiene ocho rutas y veinte recursos públicos con fuentes oficiales. **Organización Demo** contiene los registros ficticios que sirven para mostrar invitaciones, accesos y publicación.

La plantilla histórica `saferise/views/index.html` conserva cifras y referencias de la maqueta original. La portada activa en `/` usa `landing.html`.
