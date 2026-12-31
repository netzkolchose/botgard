import datetime
import pprint

from django.db import connection, models
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from picklefield.fields import PickledObjectField

from individuals.models import Individual


class TestJsonMigration(TransactionTestCase):

    MIGRATIONS_BEFORE_PICKLE_TO_JSON = [
        ("botman", "0007_customprops"),
        ("config_tables", "0001_initial"), # before json
        ("individuals", "0007_outplanting_full_name_generated"), # before json
        ("species", "0004_customprops"),
    ]

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()  # refresh applied state
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def setUp(self):
        # start tests in migration state before pickle-to-json
        self.old_apps = self.migrate(self.MIGRATIONS_BEFORE_PICKLE_TO_JSON)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_migrate_table_settings(self):
        # create old pickle-style TableSettings object
        TableSettingsOld = self.old_apps.get_model("config_tables", "TableSettings")
        UserOld = self.old_apps.get_model("auth", "User")

        user = UserOld.objects.create_user(username="User1", password="the-secret")
        TableSettingsOld.objects.create(
            user=user,
            model="test.test",
            settings=["field_a", "field_b", "field_c"],
        )

        # apply pickle-to-json migration
        new_apps = self.migrate([("config_tables", "0002_pickle_to_json")])
        TableSettingsNew = new_apps.get_model("config_tables", "TableSettings")

        # check value is correct
        ts = TableSettingsNew.objects.get(model="test.test")
        self.assertEqual(
            ["field_a", "field_b", "field_c"],
            ts.settings,
        )
        self.assertIsInstance(TableSettingsNew._meta.get_field("settings"), models.JSONField)

        # -- also test reverse migration --

        old_apps = self.migrate(self.MIGRATIONS_BEFORE_PICKLE_TO_JSON)
        TableSettingsRev = old_apps.get_model("config_tables", "TableSettings")

        ts = TableSettingsRev.objects.get(model="test.test")
        self.assertEqual(
            ["field_a", "field_b", "field_c"],
            ts.settings,
        )
        self.assertIsInstance(TableSettingsRev._meta.get_field("settings"), PickledObjectField)

    def test_migrate_individual(self):
        # -- create old pickle-style Individual object --

        BotanicGardenOld = self.old_apps.get_model("botman", "BotanicGarden")
        FamilyOld = self.old_apps.get_model("species", "Family")
        SpeciesOld = self.old_apps.get_model("species", "Species")
        TerritoryOld = self.old_apps.get_model("individuals", "Territory")
        DepartmentOld = self.old_apps.get_model("individuals", "Department")
        IndividualOld = self.old_apps.get_model("individuals", "Individual")
        OutplantingOld = self.old_apps.get_model("individuals", "Outplanting")

        garden = BotanicGardenOld.objects.create(
            code="CODE",
            name="Garden",
            number=23,
        )
        species = SpeciesOld.objects.create(
            family=FamilyOld.objects.create(genus="Genus", family="Family"),
            species="Species",
        )
        indi = IndividualOld.objects.create(
            accession_number="42",
            species=species,
            ipen_country="NO",
            ipen_transfer_restricted="0",
            ipen_garden_code=garden,
            ipen_accession_number="66",
            seed_available=True,
            seed_in_stock=False,
            created_date="2020-01-01",
            modified_date="2021-01-01",
        )
        outpl1 = OutplantingOld.objects.create(
            individual=indi,
            date="2020-01-01",
            plant_died="2021-01-01",
            department=DepartmentOld.objects.create(
                code="D1",
                name="Dep1",
                territory=TerritoryOld.objects.create(code="T1", name="Ter1"),
            ),
        )
        outpl2 = OutplantingOld.objects.create(
            individual=indi,
            date="2020-01-01",
            department=DepartmentOld.objects.create(
                code="D2",
                name="Dep2",
                territory=TerritoryOld.objects.create(code="T2", name="Ter2"),
            ),
        )
        # use real model's method to store `outplantings_generated` fields
        Individual.calc_outplantings(indi, do_save=False)
        indi.save()
        indi.refresh_from_db()

        self.assertEqual(
            [outpl1.pk, outpl2.pk],
            indi.outplantings_generated,
        )
        self.assertEqual(
            [outpl2.pk],
            indi.alive_outplantings_generated,
        )
        self.assertEqual(
            datetime.date(2020, 1, 1),
            indi.created_date,
        )
        self.assertEqual(
            datetime.date(2021, 1, 1),
            indi.modified_date,
        )

        # apply pickle-to-json migration
        new_apps = self.migrate([("individuals", "0008_pickle_to_json")])

        IndividualNew = new_apps.get_model("individuals", "Individual")
        OutplantingNew = new_apps.get_model("individuals", "Outplanting")

        # -- check values are all correct --
        indi = IndividualNew.objects.get(accession_number="42")
        outpl1, outpl2 = list(OutplantingNew.objects.all().order_by("pk"))
        self.assertEqual(
            [outpl1.pk, outpl2.pk],
            indi.outplantings_generated,
        )
        self.assertEqual(
            [outpl2.pk],
            indi.alive_outplantings_generated,
        )
        self.assertEqual(
            datetime.date(2020, 1, 1),
            indi.created_date,
        )
        self.assertEqual(
            datetime.date(2021, 1, 1),
            indi.modified_date,
        )
        self.assertIsInstance(IndividualNew._meta.get_field("outplantings_generated"), models.JSONField)
        self.assertIsInstance(IndividualNew._meta.get_field("alive_outplantings_generated"), models.JSONField)

        # -- also test reverse migration --

        old_apps = self.migrate(self.MIGRATIONS_BEFORE_PICKLE_TO_JSON)
        IndividualRev = old_apps.get_model("individuals", "Individual")
        OutplantingRev = new_apps.get_model("individuals", "Outplanting")

        indi = IndividualRev.objects.get(accession_number="42")
        outpl1, outpl2 = list(OutplantingRev.objects.all().order_by("pk"))
        self.assertEqual(
            [outpl1.pk, outpl2.pk],
            indi.outplantings_generated,
        )
        self.assertEqual(
            [outpl2.pk],
            indi.alive_outplantings_generated,
        )
        self.assertEqual(
            datetime.date(2020, 1, 1),
            indi.created_date,
        )
        self.assertEqual(
            datetime.date(2021, 1, 1),
            indi.modified_date,
        )
        self.assertIsInstance(IndividualRev._meta.get_field("outplantings_generated"), PickledObjectField)
        self.assertIsInstance(IndividualRev._meta.get_field("alive_outplantings_generated"), PickledObjectField)
