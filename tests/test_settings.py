import importlib
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

PROD_SETTINGS = "codigosPostalesMx.settings.prod"


def load_prod_settings(environ):
    sys.modules.pop(PROD_SETTINGS, None)
    with mock.patch.dict("os.environ", environ, clear=True):
        return importlib.import_module(PROD_SETTINGS)


class ProdAllowedHostsTests(SimpleTestCase):
    def tearDown(self):
        sys.modules.pop(PROD_SETTINGS, None)

    def test_refuses_to_start_without_an_explicit_host_list(self):
        for environ in (
            {"SECRET_KEY": "test"},
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": ""},
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": " , "},
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": "*"},
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": "localhost,*"},
        ):
            with (
                self.subTest(ALLOWED_HOSTS=environ.get("ALLOWED_HOSTS")),
                self.assertRaisesMessage(ImproperlyConfigured, "ALLOWED_HOSTS"),
            ):
                load_prod_settings(environ)

    def test_reads_a_comma_separated_list_ignoring_spaces(self):
        settings = load_prod_settings(
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": "zipcode-api, localhost ,"}
        )

        self.assertEqual(settings.ALLOWED_HOSTS, ["zipcode-api", "localhost"])

    def test_refuses_a_host_outside_the_list(self):
        settings = load_prod_settings(
            {"SECRET_KEY": "test", "ALLOWED_HOSTS": "zipcode-api,localhost"}
        )

        with override_settings(ALLOWED_HOSTS=settings.ALLOWED_HOSTS):
            listed = self.client.get(
                "/not/a/route/", headers={"host": "zipcode-api:8000"}
            )
            tunnel = self.client.get(
                "/not/a/route/", headers={"host": "abc123.tunnelmole.net"}
            )
            forwarded = self.client.get(
                "/not/a/route/",
                headers={
                    "host": "abc123.tunnelmole.net",
                    "x-forwarded-host": "localhost",
                },
            )

        self.assertEqual(listed.status_code, 404)
        self.assertEqual(tunnel.status_code, 400)
        self.assertEqual(forwarded.status_code, 400)

    def test_logs_each_refused_host_on_one_short_line(self):
        refused_hosts = [
            "abc123.tunnelmole.net",
            "evil\n2026-12-23 00:00:00,000 INFO forged",
            "a" * 5000 + ".example",
        ]
        request_each_host = (
            "import sys, django; django.setup(); from django.test import Client; "
            "client = Client(); "
            "[client.get('/03103/', headers={'host': host}) for host in sys.argv[1:]]"
        )
        result = subprocess.run(
            [sys.executable, "-c", request_each_host, *refused_hosts],
            cwd=Path(__file__).resolve().parent.parent,
            env={
                "PATH": os.environ.get("PATH", ""),
                "DJANGO_SETTINGS_MODULE": PROD_SETTINGS,
                "SECRET_KEY": "test",
                "ALLOWED_HOSTS": "zipcode-api,localhost",
            },
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stderr.splitlines()
        self.assertEqual(len(lines), len(refused_hosts), result.stderr)
        self.assertIn(
            "ERROR django.security.DisallowedHost Invalid HTTP_HOST header: "
            "'abc123.tunnelmole.net'.",
            lines[0],
        )
        self.assertIn("'evil\\n2026-12-23", lines[1])
        self.assertLess(len(lines[2]), 400)
