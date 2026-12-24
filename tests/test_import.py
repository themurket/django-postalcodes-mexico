# -*- coding: utf-8 -*-
import io
import os
import tempfile
import zipfile
from unittest import mock

import requests
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase

from django_postalcodes_mexico.management.commands import _utils
from django_postalcodes_mexico.models import PostalCode

FIXTURE_XML = """<?xml version="1.0" encoding="utf-8"?>
<NewDataSet xmlns="NewDataSet">
  <table>
    <d_codigo>06700</d_codigo>
    <d_asenta>Roma Norte</d_asenta>
    <D_mnpio>Cuauhtémoc</D_mnpio>
    <d_ciudad>Ciudad de México</d_ciudad>
    <d_CP>06700</d_CP>
    <c_estado>09</c_estado>
    <c_oficina>06700</c_oficina>
    <c_tipo_asenta>09</c_tipo_asenta>
    <c_mnpio>015</c_mnpio>
    <id_asenta_cpcons>0001</id_asenta_cpcons>
    <d_zona>Urbano</d_zona>
    <c_cve_ciudad>01</c_cve_ciudad>
  </table>
  <table>
    <d_codigo>06700</d_codigo>
    <d_asenta>Condesa</d_asenta>
    <D_mnpio>Cuauhtémoc</D_mnpio>
    <d_ciudad>Ciudad de México</d_ciudad>
    <d_CP>06700</d_CP>
    <c_estado>09</c_estado>
    <c_oficina>06700</c_oficina>
    <c_tipo_asenta>09</c_tipo_asenta>
    <c_mnpio>015</c_mnpio>
    <id_asenta_cpcons>0002</id_asenta_cpcons>
    <d_zona>Urbano</d_zona>
    <c_cve_ciudad>01</c_cve_ciudad>
  </table>
</NewDataSet>
"""


class ImportPostalCodesIdempotencyTest(TestCase):
    def _write_fixture(self):
        fd, path = tempfile.mkstemp(suffix=".xml")
        with os.fdopen(fd, "w", encoding="utf-8") as xml_file:
            xml_file.write(FIXTURE_XML)
        self.addCleanup(os.remove, path)
        return path

    def test_import_skips_when_already_loaded(self):
        path = self._write_fixture()

        call_command("importpostalcodesmx", file=path)
        self.assertEqual(PostalCode.objects.count(), 2)

        call_command("importpostalcodesmx", file=path)
        self.assertEqual(PostalCode.objects.count(), 2)

    def test_force_refreshes_without_duplicating(self):
        path = self._write_fixture()

        call_command("importpostalcodesmx", file=path)
        PostalCode.objects.filter(d_asenta="Condesa").delete()
        self.assertEqual(PostalCode.objects.count(), 1)

        call_command("importpostalcodesmx", file=path, force=True)
        self.assertEqual(PostalCode.objects.count(), 2)


# What Correos de México renders today, trimmed to the form the command fills in.
DOWNLOAD_PAGE = b"""<html><body>
<form method="post" action="./CodigoPostal_Exportar.aspx" id="form1">
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="view-state-rendered-now" />
<input type="hidden" name="__VIEWSTATEGENERATOR" id="__VIEWSTATEGENERATOR" value="BE1A6D2E" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="event-validation-rendered-now" />
<select name="cboEdo" id="cboEdo"><option value="00">Todos</option></select>
<input id="rblTipo_1" type="radio" name="rblTipo" value="xml" />
<input type="image" name="btnDescarga" id="btnDescarga" src="imagenes/Descarga.png" />
</form></body></html>"""

# What it answers when the tokens it gets are not the ones it rendered.
VALIDATION_ERROR_PAGE = (
    b"<html><head><title>Error de la validaci&#243;n</title></head></html>"
)


def catalog_zip(xml=FIXTURE_XML):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("CPdescarga.xml", xml)
    return buffer.getvalue()


def http_response(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = body
    response.encoding = "utf-8"
    response.url = _utils.xml_postal_codes_url
    return response


class CorreosDeMexicoSite:
    """Stands in for the download page, so no test reaches the network."""

    def __init__(self, test, page=DOWNLOAD_PAGE, download=None):
        patcher = mock.patch.object(_utils.requests, "Session")
        session_class = patcher.start()
        test.addCleanup(patcher.stop)
        self.session = session_class.return_value.__enter__.return_value
        self.session.get.return_value = http_response(page)
        self.session.post.return_value = http_response(
            catalog_zip() if download is None else download
        )


class DownloadCatalogTest(SimpleTestCase):
    def test_posts_back_the_tokens_the_page_renders_now(self):
        site = CorreosDeMexicoSite(self)

        content = _utils.fetch_zipped_xml_file()

        self.assertEqual(content, catalog_zip())
        posted = site.session.post.call_args.kwargs["data"]
        self.assertEqual(posted["__VIEWSTATE"], "view-state-rendered-now")
        self.assertEqual(posted["__EVENTVALIDATION"], "event-validation-rendered-now")
        self.assertEqual(posted["__VIEWSTATEGENERATOR"], "BE1A6D2E")
        self.assertEqual((posted["cboEdo"], posted["rblTipo"]), ("00", "xml"))

    def test_posts_only_to_the_catalog_url_whatever_the_form_says(self):
        page = DOWNLOAD_PAGE.replace(
            b'action="./CodigoPostal_Exportar.aspx"',
            b'action="http://169.254.169.254/latest/meta-data/"',
        )
        site = CorreosDeMexicoSite(self, page=page)

        _utils.fetch_zipped_xml_file()

        self.assertEqual(
            site.session.post.call_args.args, (_utils.xml_postal_codes_url,)
        )

    def test_never_waits_forever_for_the_site(self):
        site = CorreosDeMexicoSite(self)

        _utils.fetch_zipped_xml_file()

        for call in (site.session.get.call_args, site.session.post.call_args):
            self.assertEqual(call.kwargs["timeout"], _utils.download_timeout)
        self.assertTrue(all(_utils.download_timeout))

    def test_stops_when_the_page_no_longer_has_the_form(self):
        site = CorreosDeMexicoSite(
            self, page=b"<html><body>En mantenimiento</body></html>"
        )

        with self.assertRaisesMessage(
            _utils.CatalogDownloadError, 'by hand: see "Seeding"'
        ):
            _utils.fetch_zipped_xml_file()
        site.session.post.assert_not_called()

    def test_stops_when_the_answer_is_not_the_catalog_zip(self):
        CorreosDeMexicoSite(self, download=VALIDATION_ERROR_PAGE)

        with self.assertRaisesMessage(
            _utils.CatalogDownloadError, 'by hand: see "Seeding"'
        ):
            _utils.fetch_zipped_xml_file()


class ImportDownloadedCatalogTest(TestCase):
    def test_loads_the_catalog_it_downloads(self):
        CorreosDeMexicoSite(self)

        call_command("importpostalcodesmx")

        self.assertEqual(PostalCode.objects.count(), 2)

    def test_fails_with_a_clear_message_when_the_download_fails(self):
        CorreosDeMexicoSite(self, download=VALIDATION_ERROR_PAGE)

        with self.assertRaisesMessage(
            CommandError, "Could not get the postal code catalog from Correos de México"
        ):
            call_command("importpostalcodesmx")
        self.assertFalse(PostalCode.objects.exists())

    def test_fails_with_a_clear_message_when_the_site_is_unreachable(self):
        site = CorreosDeMexicoSite(self)
        site.session.get.side_effect = requests.ConnectionError(
            "Name or service not known"
        )

        with self.assertRaisesMessage(
            CommandError, "Could not get the postal code catalog from Correos de México"
        ):
            call_command("importpostalcodesmx")

    def test_a_refresh_that_fails_keeps_the_loaded_catalog(self):
        CorreosDeMexicoSite(self)
        call_command("importpostalcodesmx")

        with (
            mock.patch.object(
                PostalCode.objects, "bulk_create", side_effect=IntegrityError("bad row")
            ),
            self.assertRaises(IntegrityError),
        ):
            call_command("importpostalcodesmx", force=True)

        self.assertEqual(PostalCode.objects.count(), 2)
