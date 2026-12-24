# -*- coding: utf-8 -*-
import io
import sys
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import requests

from ...models import PostalCode

node_prefix = '{NewDataSet}'
xml_postal_codes_url = 'https://www.correosdemexico.gob.mx/SSLServicios/ConsultaCP/CodigoPostal_Exportar.aspx'
postal_codes_node_tag = '{NewDataSet}table'
# Seconds to connect, then seconds without receiving data. Without them a site
# that stops answering would hang the service's start-up forever.
download_timeout = (10, 60)
database_columns = ['d_codigo', 'd_asenta', 'D_mnpio', 'd_ciudad', 'd_CP', 'c_estado',
                   'c_oficina', 'c_tipo_asenta', 'c_mnpio', 'id_asenta_cpcons', 'd_zona', 'c_cve_ciudad']


def get_value_from_node(node, value):
    try:
        return node.find(value).text
    except:
        return ""


def generate_list_of_postalcode_objects(root, node_tag=postal_codes_node_tag):
    PostalCodes = []
    for node in root.findall(node_tag):
        data = {column: get_value_from_node(
            node, node_prefix + column) for column in database_columns}
        PostalCodes.append(data)
    return PostalCodes


class CatalogDownloadError(Exception):
    pass


class _HiddenFormFields(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == 'input' and (attributes.get('type') or '').lower() == 'hidden' and attributes.get('name'):
            self.values[attributes['name']] = attributes.get('value') or ''


def fetch_zipped_xml_file(url=xml_postal_codes_url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:84.0) Gecko/20100101 Firefox/84.0',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'es-MX,es;q=0.8,en-US;q=0.5,en;q=0.3',
        'Origin': 'https://www.correosdemexico.gob.mx',
        'Referer': url,
    }
    sys.stdout.write('Trying to connect to Mexican Postal Service (Correos de Mexico)\n')
    with requests.Session() as session:
        # The download form is an ASP.NET postback: it only accepts the
        # __VIEWSTATE and __EVENTVALIDATION tokens the page renders now, so they
        # are read from the page on every download instead of being saved.
        page = session.get(url, headers=headers, timeout=download_timeout)
        page.raise_for_status()
        form = _HiddenFormFields()
        form.feed(page.text)
        if not {'__VIEWSTATE', '__EVENTVALIDATION'} <= form.values.keys():
            raise CatalogDownloadError(
                "the download page changed and the catalog can't be downloaded automatically. "
                'Load it by hand: see "Seeding" in the django-postalcodes-mexico README.')
        data = dict(form.values, cboEdo='00', rblTipo='xml', **{'btnDescarga.x': '48', 'btnDescarga.y': '2'})
        response = session.post(url, headers=headers, data=data, timeout=download_timeout)
        response.raise_for_status()
    if not zipfile.is_zipfile(io.BytesIO(response.content)):
        raise CatalogDownloadError(
            'the site sent back a web page instead of the catalog zip. Try again in a few minutes. '
            'If it keeps failing, load it by hand: see "Seeding" in the django-postalcodes-mexico README.')
    sys.stdout.write('Response received\n')
    return response.content


def get_xml_postal_codes_data():
    with zipfile.ZipFile(io.BytesIO(fetch_zipped_xml_file())) as zipped_xml_file:
        with zipped_xml_file.open('CPdescarga.xml') as buffered_xml_file:
            try:
                root = ET.parse(buffered_xml_file).getroot()
            except Exception as e:
                sys.stderr.write(
                    'There was a problem parsing the xml data: \n' + str(e))
                exit(1)
    return root


def parse_xml_postal_codes_file(xml_file_name):
    try:
        xml_tree = ET.parse(xml_file_name).getroot()
    except Exception as e:
        sys.stderr.write(
            'There was a problem parsing the xml file, please make sure you downloaded it from Mexican Postal Service \'s official page.\n' + str(e))
        exit(1)
    return xml_tree
