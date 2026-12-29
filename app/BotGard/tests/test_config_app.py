import django.contrib.admin
import django.apps

from config_app.models import KeyValue
from .base import *
import config_app


class TestConfigApp(TestBase):

    @classmethod
    def setUpTestData(cls):
        create_test_fixtures()

    def setUp(self):
        self.login(username="User1")

    def test_individual_ipen_generated(self):
        self.assertEqual("AU-0-GARD1-1000", Individual.objects.get(accession_number="1000").ipen_generated)
        self.assertEqual("IT-0-GARD2-1001", Individual.objects.get(accession_number="1001").ipen_generated)

    def test_individual_ipen_generated_custom_jena(self):
        """test custom setting used in jena"""
        KeyValue.objects.create(key="ipen_creation_individual", type="n", value_normal_text="""
{{self.ipen_country|upper}}
-{{self.ipen_transfer_restricted}}
-{% if self.ipen_garden_code.code %}{{self.ipen_garden_code.code|upper}}{% else %}XX{% endif %}
-{{self.ipen_accession_number}}
{% if self.accession_extension and self.ipen_garden_code.code == "GARD2" %}-{{self.accession_extension}}{% endif %}
""".strip())
        for accession_number, expected_ipen in (
            ("1000", "AU-0-GARD1-1000"),
            ("1001", "IT-0-GARD2-1001-10"),
            ("1002", "CZ-0-GARD1-1002"),
            ("1003", "ES-0-GARD2-1003-W"),
        ):
            model = Individual.objects.get(accession_number=accession_number)
            model.save()
            self.assertEqual(expected_ipen, model.ipen_generated)

            # test the live ipen REST endpoint
            response = self.client.get(reverse("individuals:individual_ipen") + f"?pk={model.pk}")
            self.assertEqual(200, response.status_code)
            self.assertEqual(expected_ipen, response.content.decode())

            # override a property
            response = self.client.get(
                reverse("individuals:individual_ipen")
                + f"?pk={model.pk}&ipen_transfer_restricted=5"
            )
            self.assertEqual(200, response.status_code)
            self.assertEqual(expected_ipen.replace("-0-", "-5-"), response.content.decode())

        # also check IPEN endpoint without pk
        for expected_ipen, params in (
                ("XX-0-XXX-x", ""),
                ("AB-0-XXX-x", "?ipen_country=AB"),
                ("XX-0-ABC-x", "?ipen_garden_code=ABC"),
                ("XY-1-JENA-123", "?ipen_country=XY&ipen_transfer_restricted=1&ipen_garden_code=JENA&ipen_accession_number=123"),
        ):
            response = self.client.get(reverse("individuals:individual_ipen") + params)
            self.assertEqual(200, response.status_code)
            self.assertEqual(expected_ipen, response.content.decode())

    def test_entry_ipen_generated(self):
        model = Entry.objects.get(accession_number="10")
        self.assertEqual("xx-x-x-10", model.ipen_generated)
        model.ipen_country = "au"
        model.ipen_transfer_restricted = "1"
        model.ipen_garden_code = "1 (GARD2/Garden 2)"  # what autocomplete would fill into changeform
        model.save()
        model.refresh_from_db()
        self.assertEqual("AU-1-GARD2-10", model.ipen_generated)

    def test_entry_ipen_generated_custom(self):
        KeyValue.objects.create(key="ipen_creation_entry", type="n", value_normal_text="""
{% if self.ipen_country %}{{self.ipen_country.split.0|upper}}{% else %}xx{% endif %}
-{% if self.ipen_transfer_restricted %}{{self.ipen_transfer_restricted}}{% else %}x{% endif %}
-{% if self.get_ipen_garden_code %}{{self.get_ipen_garden_code}}{% else %}x{% endif %}
-{% if self.ipen_accession_number %}{{self.ipen_accession_number}}{% else %}x{% endif %}
{% if self.accession_extension and self.get_ipen_garden_code == "GARD2" %}-{{self.accession_extension}}{% endif %}
""".strip())
        model = Entry.objects.get(accession_number="10")
        model.ipen_country = "es"
        model.ipen_transfer_restricted = "1"
        model.ipen_garden_code = "0 (GARD1/Garden 1)"  # what autocomplete would fill into changeform
        model.accession_extension = "W"
        model.save()
        model.refresh_from_db()
        self.assertEqual("ES-1-GARD1-10", model.ipen_generated)

        model.ipen_garden_code = "1 (GARD2/Garden 2)"  # what autocomplete would fill into changeform
        model.save()
        model.refresh_from_db()
        self.assertEqual("ES-1-GARD2-10-W", model.ipen_generated)

    def test_config_app_admin(self):
        """
        Tests that value fields in changeform are properly hidden according to type
        and implicitly tests if types are correctly determined by `botgard_update_config` task.
        """
        from config_app.management.commands.botgard_update_config import update_config_in_database
        update_config_in_database()

        field_names = ["value_en", "value_json", "value_normal_text", "value_geo"]
        for config_key, expected_visible in (
                ("site_branding", {"value_en": True}),
                ("accession_generation", {"value_json": True}),
                ("hide_department_name", {"value_json": True}),
                ("ipen_creation_individual", {"value_normal_text": True}),
                ("geo_location", {"value_geo": True}),
        ):
            response = self.client.get(reverse(
                "admin:config_app_keyvalue_change",
                args=(KeyValue.objects.get(key=config_key).pk, )
            ))
            form = self.get_soup(response.content).find("form", {"id": "keyvalue_form"})
            for field_name in field_names:
                elem = form.find("div", {"class": f"field-{field_name}"})
                self.assertTrue(elem, f"config_key='{config_key}', field_name='{field_name}'")
                class_str = elem.attrs["class"]
                if expected_visible.get(field_name):
                    self.assertNotIn("hidden", class_str)
                else:
                    self.assertIn("hidden", class_str)

    def test_config_app_caching(self):
        self.assertFalse(config_app.get_value_cached("hide_department_name"))

        kv = KeyValue.objects.create(
            key="hide_department_name",
            value_json=True,
            type="j",
        )

        self.assertTrue(config_app.get_value_cached("hide_department_name"))

        kv.value_json = False
        kv.save()

        self.assertFalse(config_app.get_value_cached("hide_department_name"))
