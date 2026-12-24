from unittest import mock

from django.db import OperationalError
from django.test import TestCase, override_settings

from django_postalcodes_mexico.models import PostalCode


@override_settings(ROOT_URLCONF="codigosPostalesMx.urls")
class HealthTests(TestCase):
    def load_one_postal_code(self):
        PostalCode.objects.create(
            d_codigo="03103",
            d_asenta="Del Valle Centro",
            D_mnpio="Benito Juárez",
            d_ciudad="Ciudad de México",
            d_CP="03101",
            c_estado="09",
            c_oficina="03101",
            c_tipo_asenta="09",
            c_mnpio="014",
            id_asenta_cpcons="0001",
            d_zona="Urbano",
            c_cve_ciudad="01",
        )

    def test_healthy_once_the_catalog_is_loaded(self):
        self.load_one_postal_code()

        response = self.client.get("/health/")
        head = self.client.head("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(head.status_code, 200)

    def test_unavailable_while_the_catalog_is_empty(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    def test_unavailable_without_details_when_the_database_does_not_answer(self):
        with mock.patch.object(
            PostalCode.objects,
            "exists",
            side_effect=OperationalError("could not connect to server at 10.0.0.5"),
        ):
            response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    def test_only_answers_reads(self):
        self.assertEqual(self.client.post("/health/").status_code, 405)

    def test_checks_the_host_like_every_other_route(self):
        self.load_one_postal_code()

        with override_settings(ALLOWED_HOSTS=["localhost"]):
            probe = self.client.get("/health/", headers={"host": "localhost:8000"})
            tunnel = self.client.get(
                "/health/", headers={"host": "abc123.tunnelmole.net"}
            )

        self.assertEqual(probe.status_code, 200)
        self.assertEqual(tunnel.status_code, 400)
