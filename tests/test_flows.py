from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import json
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from app import PAGE_STYLESHEETS, create_app, page_stylesheets_for_endpoint
from saferise.models.supabase import SupabaseError
from saferise.models.usuario import onboarding


ADMIN = "/administrador"
ORG_ADMIN = "/administrador-organizacion"
ORG_USER = "/usuario-organizacion/"
PRIMARY = "58a3bbc3-287f-4af5-be9f-15e56e446415"
SECONDARY = "f77d2ad2-ed3d-487c-b95f-271aa2db2abc"
MEMBERSHIP = "d20cccf0-3680-4262-b689-25ecb208528c"
GLOBAL_MODEL = "saferise.models.administrador.dashboard"
ORG_MODEL = "saferise.models.administrador_organizacion.dashboard"
USER_MODEL = "saferise.models.usuario"


class RecommendationOrdering(TestCase):
    def test_assigned_routes_appear_in_descending_score_order(self):
        first = {"id": 10, "category_id": 1}
        second = {"id": 11, "category_id": 2}
        third = {"id": 12, "category_id": 1}
        diagnosis = {"id": 8, "diagnosis_results": [
            {"category_id": 1, "score": 50}, {"category_id": 2, "score": 83},
        ]}
        with patch(f"{USER_MODEL}.onboarding.request", return_value=[
            {"route": first}, {"route": None}, {"route": second}, {"route": third},
        ]):
            self.assertEqual(onboarding.assigned_routes("test-token", diagnosis), [second, first, third])


class RoleFlows(TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True, "SECRET_KEY": "test-secret", "SESSION_COOKIE_SECURE": False,
            "SUPABASE_URL": "https://example.invalid", "SUPABASE_KEY": "test-key",
        })
        self.client = self.app.test_client()
        self.stack = self.enterContext(ExitStack())
        now = datetime.now(timezone.utc)
        self.institution = {
            "id": PRIMARY, "name": "Organización A", "enabled": True, "active": True,
            "valid_from": (now - timedelta(days=1)).isoformat(),
            "valid_until": (now + timedelta(days=12)).isoformat(), "seat_limit": 10,
        }
        self.other_institution = {**self.institution, "id": SECONDARY, "name": "Organización B"}
        self.expiry = (now + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.questionnaire = {
            "id": 3, "title": "Diagnóstico", "version": 1, "is_active": True,
            "questions": [{
                "id": 4, "position": 1, "question_text": "¿Te interesa el tema?", "is_required": True,
                "question_options": [{"id": 5, "position": 1, "option_text": "Me interesa", "score": 2}],
            }],
        }
        self.diagnosis = {"id": 8, "generated_at": now.isoformat(), "diagnosis_results": []}
        self.resource = {
            "id": 9, "title": "Guía de prueba", "url": "https://example.org", "kind": "guide",
            "route_id": 10, "institution_id": PRIMARY, "published": True,
        }
        self.route = {
            "id": 10, "title": "Empleo", "description": "Ruta de prueba",
            "category": {"name": "Trabajo"}, "category_id": 1, "published": True,
            "resources": [self.resource],
        }
        self.auth = self.mock("saferise.models.auth.sign_in", side_effect=self.credentials)
        for name, rows in {
            "questionnaire": self.questionnaire, "diagnosis": self.diagnosis,
            "diagnosis_history": [self.diagnosis, {**self.diagnosis, "id": 7}],
            "assigned_routes": [self.route], "catalog": [self.route], "submit": 8,
        }.items():
            self.mock(f"{USER_MODEL}.onboarding.{name}", return_value=rows)
        self.mock(f"{USER_MODEL}.profile.get", return_value={"full_name": "Ana", "email": "user@example.org"})
        self.mock(f"{USER_MODEL}.memberships.current", return_value=[self.institution])
        self.active = self.mock(f"{USER_MODEL}.memberships.active", return_value=[])
        self.mock(f"{USER_MODEL}.memberships.resources", return_value=[self.resource])
        self.mock(f"{USER_MODEL}.library.saved_resources", return_value=[{"resource": self.resource}])
        self.mock(f"{USER_MODEL}.library.completed_routes", return_value=[{"route": self.route}])
        self.mock(f"{GLOBAL_MODEL}.has_role", side_effect=lambda token, user: token == "global-token" and user == "global")
        self.mock(f"{ORG_MODEL}.institutions", side_effect=lambda token, user: [self.institution] if user == "manager" else [])

    def mock(self, target, **kwargs):
        return self.stack.enter_context(patch(target, **kwargs))

    @staticmethod
    def credentials(email, password):
        if password != "correct":
            raise SupabaseError(400)
        user = email.split("@")[0]
        return {"access_token": f"{user}-token", "user": {"id": user}}

    def post(self, path, **fields):
        with self.client.session_transaction() as session:
            csrf = session["csrf_token"]
        return self.client.post(path, data={**fields, "csrf_token": csrf})

    def login(self, user="user", path="/ingresar"):
        self.assertEqual(self.client.get(path).status_code, 200)
        return self.post(path, email=f"{user}@example.org", password="correct")

    def assert_pages(self, *paths):
        for path in paths:
            with self.subTest(path=path), self.client.get(path) as response:
                self.assertEqual(response.status_code, 200)

    def test_public_access_authentication_and_logout(self):
        self.mock("saferise.models.support.violet_points", return_value=[{"name": "Punto", "address": "Dirección", "hours": ""}])
        self.assert_pages("/", "/ingresar", "/registro", "/apoyo", "/static/logo.png")
        for path, target in (
            ("/inicio", "/ingresar"), ("/catalogo", "/ingresar"),
            (ORG_USER, "/ingresar"), (ADMIN + "/", ADMIN + "/ingresar"),
            (ORG_ADMIN + "/", ORG_ADMIN + "/ingresar"),
        ):
            self.assertEqual(self.client.get(path).location, target)
        self.assertEqual(self.client.post("/ingresar").status_code, 303)
        self.assertEqual(self.post("/ingresar", email="user@example.org", password="incorrect").status_code, 401)
        signup = self.mock("saferise.models.auth.sign_up", return_value={})
        response = self.post("/registro", email="new@example.org", password="password-test", full_name="Ana", purpose="empleo", location="tulancingo")
        self.assertEqual(response.location, "/ingresar")
        signup.assert_called_once_with("new@example.org", "password-test", "Ana", purpose="empleo", location="tulancingo")
        self.assertEqual(self.login().location, "/inicio")
        self.assert_pages("/inicio")
        self.assertEqual(self.client.post("/salir", data={}).status_code, 400)
        self.assertEqual(self.post("/salir").location, "/")
        self.assertEqual(self.client.get("/inicio").location, "/ingresar")

    def test_regular_user_diagnosis_catalog_list_and_profile(self):
        self.login()
        self.assert_pages("/inicio", "/cuestionario", "/rutas/8", "/catalogo", "/mi-lista", "/perfil", "/perfil/contrasena", "/membresia")
        self.assertIn(b'class="brand" href="/inicio"', self.client.get("/perfil").data)
        self.assertIn(b'href="/mi-lista" aria-current="page"', self.client.get("/mi-lista").data)
        self.assertEqual(self.post("/cuestionario", questionnaire_id=2, question_4=5).status_code, 409)
        self.assertEqual(self.post("/cuestionario", questionnaire_id=3, question_4=99).status_code, 400)
        self.assertEqual(self.post("/cuestionario", questionnaire_id=3, question_4=5).location, "/rutas/8")
        self.assertEqual(self.client.get("/mis-rutas").location, "/rutas/8")
        self.assertIn(b"Sin coincidencias", self.client.get("/catalogo?q=no-existe").data)
        self.assertIn(b"Empleo", self.client.get("/catalogo?q=Empleo&area=Trabajo").data)
        self.assertIn(b"/rutas/7", self.client.get("/perfil").data)
        update = self.mock(f"{USER_MODEL}.profile.update", return_value=True)
        self.assertEqual(self.post("/perfil", full_name="Ana", occupation="Estudiante", education_level="Superior").location, "/perfil")
        update.assert_called_once()
        entry = self.mock(f"{USER_MODEL}.library.set_entry")
        self.assertEqual(
            self.post("/mi-lista/recurso/9", action="add", source="web.catalog", route_id=10, q="Empleo").location,
            "/catalogo?q=Empleo#ruta-10",
        )
        for path in ("/mi-lista/recurso/9", "/mi-lista/ruta/10"):
            self.assertEqual(self.post(path, action="add").location, "/mi-lista")
            self.assertEqual(self.post(path, action="remove").location, "/mi-lista")
        self.assertEqual(entry.call_count, 5)
        change = self.mock("saferise.models.auth.change_password")
        fields = {"current_password": "correct", "new_password": "new-password"}
        self.assertEqual(self.post("/perfil/contrasena", **fields, confirmation="other").status_code, 400)
        self.assertEqual(self.post("/perfil/contrasena", **fields, confirmation="new-password").location, "/ingresar")
        change.assert_called_once_with("user-token", "correct", "new-password")
        self.assertEqual(self.client.get("/perfil").location, "/ingresar")

    def test_institutional_member_redeems_and_switches_organizations(self):
        self.login()
        self.assertEqual(self.client.get(ORG_USER).location, "/membresia")
        redeem = self.mock(f"{USER_MODEL}.memberships.redeem", side_effect=[SupabaseError(400), SECONDARY])
        self.assertEqual(self.post("/membresia", code="revoked").status_code, 400)
        response = self.post("/membresia", code="valid")
        target = urlsplit(response.location)
        self.assertEqual(target.path, ORG_USER)
        self.assertEqual(parse_qs(target.query), {"institucion": [SECONDARY]})
        redeem.assert_called_with("user-token", "valid")
        self.active.return_value = [
            {"institution_id": PRIMARY, "institution": self.institution},
            {"institution_id": SECONDARY, "institution": self.other_institution},
        ]
        self.assertEqual(self.client.get("/inicio").location, ORG_USER)
        page = self.client.get(response.location).get_data(as_text=True)
        self.assertIn("Organización B", page)
        self.assertIn("Tu licencia vence", page)
        self.assertIn("Ver mis membresías", page)
        self.assertIn("/mi-lista", page)
        self.assertIn(f'class="brand" href="{ORG_USER}"'.encode(), self.client.get("/perfil").data)
        self.assertIn("Organización B", self.client.get(ORG_USER).get_data(as_text=True))
        self.assertEqual(self.client.get(ORG_USER + "?institucion=una-ajena").status_code, 404)
        self.assertEqual(self.client.get(ADMIN + "/").status_code, 403)
        self.assertEqual(self.client.get(ORG_ADMIN + "/").status_code, 403)
        self.active.return_value = [{"institution_id": PRIMARY, "institution": self.institution}]
        self.assertIn("Organización A", self.client.get(ORG_USER).get_data(as_text=True))
        self.active.return_value = []
        self.assertEqual(self.client.get(response.location).location, "/membresia")
        self.assertIn(b'class="brand" href="/inicio"', self.client.get("/perfil").data)

    def test_results_display_the_scale_of_each_diagnosis(self):
        self.login()
        diagnosis = self.mock(f"{USER_MODEL}.onboarding.diagnosis")
        result = {"category": {"name": "Trabajo"}, "priority": "high"}
        diagnosis.return_value = {
            **self.diagnosis, "engine_version": "saferise-v2", "diagnosis_results": [{**result, "score": 83}],
        }
        self.assertIn(b"83/100", self.client.get("/rutas/8").data)
        diagnosis.return_value = {
            **self.diagnosis, "engine_version": "saferise-v1", "diagnosis_results": [{**result, "score": 2}],
        }
        historical = self.client.get("/rutas/8").data
        self.assertIn(b"Puntaje 2", historical)
        self.assertNotIn(b"2/100", historical)

    def test_organization_admin_manages_access_and_drafts(self):
        self.assertEqual(self.login("user", ORG_ADMIN + "/ingresar").status_code, 403)
        self.assertEqual(self.login("manager", ORG_ADMIN + "/ingresar").location, ORG_ADMIN + "/")
        draft = {**self.resource, "published": False, "routes": {"title": "Empleo"}}
        self.mock(f"{ORG_MODEL}.license_stats", return_value={"active_accesses": 1, "registrations": 1, "seat_limit": 10})
        self.mock(f"{ORG_MODEL}.member_accesses", return_value=[
            {"membership_id": MEMBERSHIP, "joined_at": self.institution["valid_from"], "revoked_at": None},
        ])
        self.mock(f"{ORG_MODEL}.institutional_resources", return_value=[draft])
        self.mock(f"{ORG_MODEL}.published_routes", return_value=[self.route])
        self.mock(f"{ORG_MODEL}.draft_resource", return_value=draft)
        propose = self.mock(f"{ORG_MODEL}.propose_resource")
        update = self.mock(f"{ORG_MODEL}.update_draft", return_value=[draft])
        rpc = self.mock(f"{ORG_MODEL}.institution_rpc", side_effect=["demo-code", None, None])
        self.assert_pages(ORG_ADMIN + "/", ORG_ADMIN + "/recursos/9/editar")
        self.assertEqual(self.client.get("/").location, ORG_ADMIN + "/")
        for section, expected in (
            ("invitaciones", b"Generar c"), ("accesos", MEMBERSHIP[:8].encode()),
            ("recursos", b"Editar borrador"), ("licencia", b"Vigencia y cupo"),
        ):
            with self.subTest(section=section):
                page = self.client.get(ORG_ADMIN + f"/?seccion={section}")
                self.assertEqual(page.status_code, 200)
                self.assertIn(expected, page.data)
                self.assertIn(f'class="brand" href="{ORG_ADMIN}/?organizacion={PRIMARY}"'.encode(), page.data)
                self.assertIn(f"seccion={section}\" aria-current=\"page\"".encode(), page.data)
        self.assertEqual(self.client.get(ORG_ADMIN + "/?seccion=no-existe").status_code, 404)
        self.assertEqual(self.client.get(ORG_ADMIN + f"/?organizacion={SECONDARY}").status_code, 403)
        self.assertEqual(self.post(ORG_ADMIN + f"/invitaciones?organizacion={SECONDARY}", uses=2, expires_at=self.expiry).status_code, 403)
        self.assertEqual(self.post(ORG_ADMIN + "/invitaciones", uses=0, expires_at=self.expiry).status_code, 303)
        rpc.assert_not_called()
        issued = self.post(ORG_ADMIN + "/invitaciones", uses=2, expires_at=self.expiry)
        self.assertIn(b"demo-code", issued.data)
        self.assertEqual(issued.headers["Cache-Control"], "no-store")
        self.assertNotIn("demo-code", issued.headers["Set-Cookie"])
        self.assertIn("seccion=invitaciones", self.post(ORG_ADMIN + "/invitaciones/revocar", code="demo-code").location)
        self.assertIn("seccion=accesos", self.post(ORG_ADMIN + f"/accesos/{MEMBERSHIP}/revocar").location)
        self.assertEqual([call.args[2] for call in rpc.call_args_list], [
            "create_saferise_invitation", "revoke_saferise_invitation", "revoke_saferise_membership",
        ])
        fields = {"title": "Guía", "kind": "guide", "route_id": 10, "url": "https://example.org"}
        self.assertEqual(self.post(ORG_ADMIN + "/recursos", **fields).status_code, 303)
        self.assertEqual(self.post(ORG_ADMIN + "/recursos/9/editar", **fields).status_code, 303)
        propose.assert_called_once()
        update.assert_called_once()
        self.assertEqual(self.client.get(ADMIN + "/").status_code, 403)
        self.assertEqual(self.post("/salir").location, ORG_ADMIN + "/ingresar")

    def test_inactive_license_explains_why_invitations_are_unavailable(self):
        self.institution["enabled"] = False
        self.login("manager", ORG_ADMIN + "/ingresar")
        self.mock(f"{ORG_MODEL}.license_stats", return_value={"active_accesses": 0, "registrations": 1, "seat_limit": 10})
        rpc = self.mock(f"{ORG_MODEL}.institution_rpc")
        page = self.client.get(ORG_ADMIN + "/?seccion=invitaciones")
        self.assertIn(b"deshabilitada", page.data)
        self.assertNotIn(b'name="expires_at"', page.data)
        response = self.post(ORG_ADMIN + "/invitaciones", uses=1, expires_at=self.expiry)
        self.assertEqual(response.status_code, 303)
        self.assertIn(b"Necesitas una licencia vigente", self.client.get(response.location).data)
        rpc.assert_not_called()

    def test_global_admin_manages_institutions_catalog_points_and_questionnaire(self):
        self.assertEqual(self.login("user", ADMIN + "/ingresar").status_code, 403)
        self.assertEqual(self.login("global", ADMIN + "/ingresar").location, ADMIN + "/")
        records = {
            "institutions": [self.institution], "routes": [self.route], "resources": [self.resource],
            "diagnosis_categories": [{"id": 1, "name": "Trabajo", "is_active": True}], "questionnaires": [self.questionnaire],
            "violet_points": [{"id": 1, "name": "Punto", "address": "Dirección", "hours": "", "published": True}],
            "saferise_admin_events": [],
        }
        stats = {"accounts": 1, "diagnoses": 1, "institutions": 1, "published_routes": 1, "pending_resources": 1, "institution_admins": 1}
        self.mock(f"{GLOBAL_MODEL}.rows", side_effect=lambda token, table, *args, **kwargs: records[table])
        rpc = self.mock(f"{GLOBAL_MODEL}.rpc", side_effect=lambda token, name, **fields: stats if name == "saferise_admin_overview" else True)
        save = self.mock(f"{GLOBAL_MODEL}.save", return_value=[{"id": 1}])
        self.assert_pages(*(ADMIN + page for page in ("/", "/instituciones", "/catalogo", "/puntos", "/cuestionario", "/auditoria")))
        questionnaire_page = self.client.get(ADMIN + "/cuestionario").data
        self.assertIn("Agregar pregunta".encode(), questionnaire_page)
        self.assertIn("Texto de la pregunta".encode(), questionnaire_page)
        self.assertNotIn(b"Preguntas y opciones (JSON)", questionnaire_page)
        self.assertIn(f'class="brand" href="{ADMIN}/"'.encode(), self.client.get(ADMIN + "/instituciones").data)
        self.mock("saferise.models.support.violet_points", return_value=[])
        help_page = self.client.get("/apoyo").data
        self.assertIn(f'class="brand" href="{ADMIN}/"'.encode(), help_page)
        self.assertNotIn(b'class="portal-nav"', help_page)
        self.assertEqual(self.client.get("/").location, ADMIN + "/")
        self.assertEqual(self.client.get("/ingresar").location, ADMIN + "/")
        license_fields = {"name": "Organización", "valid_from": "2026-01-01T00:00", "valid_until": "2027-01-01T00:00", "seat_limit": 10, "enabled": "on"}
        route_fields = {"title": "Empleo", "description": "Ruta", "category_id": 1, "published": "on"}
        point_fields = {"name": "Punto", "address": "Dirección", "hours": "10 a 16", "published": "on"}
        actions = (
            ("/instituciones", license_fields), (f"/instituciones/{PRIMARY}", license_fields),
            (f"/instituciones/{PRIMARY}/administradores", {"email": "manager@example.org", "action": "assign"}),
            (f"/instituciones/{PRIMARY}/administradores", {"email": "manager@example.org", "action": "remove"}),
            ("/rutas", route_fields), ("/rutas/10", route_fields),
            ("/recursos", {"title": "Guía", "kind": "guide", "route_id": 10, "url": "https://example.org"}),
            ("/recursos/9/publicacion", {"action": "publish"}), ("/recursos/9/publicacion", {"action": "unpublish"}),
            ("/puntos", point_fields), ("/puntos/1", point_fields), ("/cuestionario/3/activar", {}),
            ("/cuestionario/3/desactivar", {}),
        )
        for path, fields in actions:
            with self.subTest(path=path):
                self.assertEqual(self.post(ADMIN + path, **fields).status_code, 303)
        self.assertEqual(save.call_count, 9)
        self.assertIn("saferise_admin_activate_questionnaire", [call.args[1] for call in rpc.call_args_list])
        questions = [{"category_id": 1, "text": "¿Qué necesitas?", "required": True, "options": [
            {"text": "No por ahora", "score": 0}, {"text": "Me interesa", "score": 1},
        ]}]
        self.assertEqual(self.post(ADMIN + "/cuestionario/guardar", title="Nueva versión", description="", questions_json=json.dumps(questions)).status_code, 303)
        self.assertEqual(self.post(ADMIN + "/cuestionario/areas", name="Seguridad", is_active="on").status_code, 303)
        self.assertEqual(self.post(ADMIN + "/cuestionario/areas", category_id=1, name="Trabajo", is_active="on").status_code, 303)
        self.assertEqual(rpc.call_args_list[-3].args[1], "saferise_admin_save_questionnaire")
        self.assertEqual(rpc.call_args_list[-2].kwargs["p_enabled"], True)
        self.assertEqual(self.post("/salir").location, ADMIN + "/ingresar")
        self.assertEqual(self.client.get(ADMIN + "/").location, ADMIN + "/ingresar")

    def test_admin_session_stays_in_admin_area_and_error_returns_to_admin_panel(self):
        self.login("global", ADMIN + "/ingresar")
        self.assertEqual(self.client.get("/inicio").location, ADMIN + "/")
        self.assertEqual(self.client.get("/cuestionario").location, ADMIN + "/")
        def database_rows(token, table, fields, **kwargs):
            if table == "questionnaires":
                return []
            if table == "diagnosis_categories" and "is_active" in fields:
                raise SupabaseError(400, "42703")
            if table == "diagnosis_categories":
                return [{"id": 1, "name": "Trabajo"}]
            return []

        self.mock(f"{GLOBAL_MODEL}.rows", side_effect=database_rows)
        with self.assertLogs(level="WARNING") as captured:
            response = self.client.get(ADMIN + "/cuestionario")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"La base de datos todav\xc3\xada no tiene aplicada la migraci\xc3\xb3n", response.data)
        self.assertIn("code=42703", " ".join(captured.output))
        self.assertTrue(response.headers["X-Request-ID"])

    def test_expired_admin_session_returns_to_its_own_login(self):
        self.login("global", ADMIN + "/ingresar")
        with patch(f"{GLOBAL_MODEL}.has_role", side_effect=SupabaseError(401)):
            self.assertEqual(self.client.get(ADMIN + "/").location, ADMIN + "/ingresar")
        with self.client.session_transaction() as session:
            self.assertNotIn("access_token", session)


class ViewStylesAndPublicInfo(TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "SESSION_COOKIE_SECURE": False,
            "SUPABASE_URL": "https://example.invalid",
            "SUPABASE_KEY": "test-key",
        })
        self.client = self.app.test_client()

    def test_stylesheets_are_selected_by_view_type(self):
        cases = {
            "web.landing": "landing",
            "web.login": "auth",
            "web.register": "auth",
            "web.help_page": "support",
            "web.questionnaire": "user",
            "administrador.inicio": "admin",
            "administrador_organizacion.resource_form": "org-admin",
            "usuario_organizacion.inicio": "org-user",
        }
        for endpoint, stylesheet in cases.items():
            with self.subTest(endpoint=endpoint):
                self.assertIn(stylesheet, page_stylesheets_for_endpoint(endpoint))
        self.assertEqual(page_stylesheets_for_endpoint(None), ())

    def test_versioned_page_stylesheets_are_linked_and_served(self):
        from hashlib import sha256
        from pathlib import Path

        static_root = Path(self.app.static_folder)
        for name in PAGE_STYLESHEETS:
            with self.subTest(stylesheet=name):
                path = static_root / "pages" / f"{name}.css"
                expected_version = sha256(path.read_bytes()).hexdigest()[:12]
                self.assertEqual(self.app.jinja_env.globals["css_versions"][name], expected_version)
                response = self.client.get(f"/static/pages/{name}.css?v={expected_version}")
                self.assertEqual(response.status_code, 200)
                self.assertIn("text/css", response.content_type)
                self.assertTrue(response.data.strip())
                response.close()

        for endpoint, path, stylesheet in (
            ("web.landing", "/", "landing"),
            ("web.login", "/ingresar", "auth"),
            ("web.register", "/registro", "auth"),
        ):
            with self.subTest(page=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                version = self.app.jinja_env.globals["css_versions"][stylesheet]
                self.assertIn(f"/static/pages/{stylesheet}.css?v={version}", response.get_data(as_text=True))

        from unittest.mock import patch
        with patch("saferise.controllers.usuario.web.support.violet_points", return_value=[]):
            support_response = self.client.get("/apoyo")
        support_version = self.app.jinja_env.globals["css_versions"]["support"]
        self.assertIn(f"/static/pages/support.css?v={support_version}", support_response.get_data(as_text=True))

        with self.app.test_request_context("/status"):
            status_html = self.app.jinja_env.get_template("status.html").render(message="Aviso")
        status_version = self.app.jinja_env.globals["css_versions"]["status"]
        self.assertIn(f"/static/pages/status.css?v={status_version}", status_html)

    def test_landing_prices_and_support_directory_are_clear(self):
        landing = self.client.get("/").get_data(as_text=True)
        for phrase in (
            "$0", "Registro y perfil", "Diagnóstico personalizado", "Rutas personalizadas",
            "Directorios de apoyo", "Recursos informativos", "Comunidades de networking",
            "$67.50 MXN", "$94.50 MXN", "$135.00 MXN", "$175.50 MXN",
            "Mentorías personalizadas", "escenario ilustrativo", "SafeRise no procesa pagos",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, landing)

        from unittest.mock import patch
        with patch("saferise.controllers.usuario.web.support.violet_points", return_value=[]):
            support = self.client.get("/apoyo").get_data(as_text=True)
        for phrase in ("no agenda citas", "tel:911", "tel:079", "PROFEDET", "Instancia Municipal", "Instituto Hidalguense"):
            with self.subTest(contact=phrase):
                self.assertIn(phrase.casefold(), support.casefold())
