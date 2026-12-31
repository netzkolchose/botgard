from django.db import connection, models
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from picklefield.fields import PickledObjectField


class TestJsonMigration(TransactionTestCase):

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()  # refresh applied state
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def setUp(self):
        self.old_apps = self.migrate([
            ("config_tables", "0001_initial"),
            #("individuals", "0007_outplanting_full_name_generated"),
        ])
        #Person = old_apps.get_model(self.app, "Person")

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

        old_apps = self.migrate([("config_tables", "0001_initial")])
        TableSettingsRev = old_apps.get_model("config_tables", "TableSettings")

        ts = TableSettingsRev.objects.get(model="test.test")
        self.assertEqual(
            ["field_a", "field_b", "field_c"],
            ts.settings,
        )
        self.assertIsInstance(TableSettingsRev._meta.get_field("settings"), PickledObjectField)
