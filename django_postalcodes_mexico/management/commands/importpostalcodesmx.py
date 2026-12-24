# -*- coding: utf-8 -*-
import io
import zipfile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
import xml.etree.ElementTree as ET

from ...models import PostalCode
from ._utils import (
    get_value_from_node,
    generate_list_of_postalcode_objects,
    get_xml_postal_codes_data,
    parse_xml_postal_codes_file,
)


class Command(BaseCommand):
    help = "Creates a postal code database using the xml data from the Mexican Postal Service (Correos de Mexico)"

    def add_arguments(self, parser):

        # Named (optional) arguments
        parser.add_argument(
            "--file",
            nargs="?",
            const="CPdescarga.xml",
            type=str,
            help="Specify the xml file that contains the postal codes",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Re-import even if postal codes are already loaded",
        )

    def get_function_for_processing_xml_postal_codes(self, xml_file_name):
        if xml_file_name:
            return parse_xml_postal_codes_file(xml_file_name)
        return get_xml_postal_codes_data()

    def handle(self, *args, **options):
        if PostalCode.objects.exists() and not options["force"]:
            self.stdout.write(
                self.style.WARNING(
                    "Postal codes are already loaded; skipping import. Use --force to refresh."
                )
            )
            return
        try:
            xml_tree = self.get_function_for_processing_xml_postal_codes(
                options["file"]
            )
        except Exception as e:
            raise CommandError(
                f"Could not get the postal code catalog from Correos de México: {e}"
            ) from e
        PostalCodes = []
        self.stdout.write(
            self.style.WARNING("This process can take a few minutes, please be patient")
        )
        postalCodes = generate_list_of_postalcode_objects(xml_tree)
        self.stdout.write("Creating database...")
        # One transaction: a refresh that fails halfway keeps the old catalog,
        # and lookups keep answering from it until the new one is committed.
        with transaction.atomic():
            PostalCode.objects.all().delete()
            PostalCode.objects.bulk_create([PostalCode(**data) for data in postalCodes])
        self.stdout.write(
            self.style.SUCCESS(
                "The postal code database has been successfully populated"
            )
        )
