"""Security controls added after the December 2026 audit (D52)."""

import io
import os
import subprocess
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase
from PIL import Image

UPLOAD = "/management/summernote/upload_attachment/"
EDITOR = "/management/summernote/editor/id_body/"
LOGIN = "/management/admin/login/"


def _png():
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1)).save(buffer, "PNG")
    return SimpleUploadedFile("p.png", buffer.getvalue(), "image/png")


class EditorAccessTests(TestCase):
    def test_anonymous_and_non_staff_cannot_upload(self):
        from django_summernote.models import Attachment

        get_user_model().objects.create_user("visitor", password="x")
        visitor = Client()
        visitor.force_login(get_user_model().objects.get(username="visitor"))
        for client in (self.client, visitor):
            response = client.post(UPLOAD, {"files": _png()})
            self.assertRedirects(
                response, f"/management/admin/login/?next={UPLOAD}", fetch_redirect_response=False
            )
            self.assertEqual(client.get(EDITOR).status_code, 302)
        self.assertEqual(Attachment.objects.count(), 0)

    def test_staff_keep_the_editor_and_load_no_external_script(self):
        self.client.force_login(get_user_model().objects.create_user("e", is_staff=True))
        # No file: past the access checks, nothing stored.
        self.assertEqual(self.client.post(UPLOAD).status_code, 400)
        response = self.client.get(EDITOR)
        self.assertContains(response, "admin/js/vendor/jquery/jquery.min.js")
        self.assertNotContains(response, "code.jquery.com")

    def test_upload_setting_holds_without_the_route_decorator(self):
        self.assertTrue(settings.SUMMERNOTE_CONFIG["attachment_require_authentication"])


class LoginLockoutTests(TestCase):
    def test_client_is_locked_out_after_five_failures(self):
        get_user_model().objects.create_superuser("root", password="right")
        for _ in range(settings.AXES_FAILURE_LIMIT):
            self.client.post(LOGIN, {"username": "root", "password": "wrong"})
        good = {"username": "root", "password": "right"}
        self.assertEqual(self.client.post(LOGIN, good).status_code, 429)
        # Another client is not affected.
        other = Client(REMOTE_ADDR="198.51.100.7")
        self.assertEqual(other.post(LOGIN, good).status_code, 302)


class HeaderTests(TestCase):
    def test_public_policy_allows_no_inline_script(self):
        response = self.client.get("/")
        csp = response["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertNotIn("script-src", csp)
        self.assertIn("camera=()", response["Permissions-Policy"])

    def test_admin_has_its_own_policy(self):
        csp = self.client.get(LOGIN)["Content-Security-Policy"]
        self.assertIn("script-src 'self' 'unsafe-inline'", csp)

    def test_query_pages_are_not_cached(self):
        for path in ("/resultados/", "/depositos-judiciales/resultado/"):
            response = self.client.get(path, {"nit": "00000"})
            self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_security_txt(self):
        response = self.client.get("/.well-known/security.txt")
        self.assertContains(response, "Contact: http://testserver/contacto/")
        self.assertContains(response, "Expires: ")


class SettingsTests(SimpleTestCase):
    def test_server_does_not_start_without_its_own_key(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
        run = subprocess.run(
            [sys.executable, "-c", "import amud_site.settings"],
            cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, timeout=30,
        )  # fmt: skip
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY must be set", run.stderr)
