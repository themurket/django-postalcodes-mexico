import importlib
import sys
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
