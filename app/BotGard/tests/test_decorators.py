from labels import valid_filename
from tools.decorators import change_link_decorator, delete_link_decorator
from .base import *

class TestDecorators(TestBase):

    @classmethod
    def setUpTestData(cls):
        create_test_fixtures()

    def setUp(self):
        self.login("User1")

    def get_model_decorators(self) -> List[Tuple[
            Type[models.Model], admin.ModelAdmin, List[str]
    ]]:
        """Get list of all model classes, model admins and all *_decorator method names"""
        ret = []
        for model_class, model_admin in self.get_model_admins():
            decorators = sorted(
                name
                for name in model_class.__dict__.keys()
                if name.endswith("_decorator")
            )
            ret.append((model_class, model_admin, decorators))
        return ret

    def dump_decorators(self, model_class: Type[models.Model]):
        """
        Debugging tool to print all @configurable decorators and the changelist's
        first column entries for each
        """
        self.assertTrue(issubclass(model_class, Configurable))
        cl = self.get_changelist(model_class._meta.app_label, model_class._meta.model_name)
        decorators = sorted(
            d for d in cl.get_all_possible_columns()
            if d.endswith("_decorator")
        )
        cl.set_columns(decorators)
        print(f"--- {model_class.__name__} decorators ---")
        for deco in decorators:
            print(f"{deco:30}: {cl.rows_html[0][deco]}")

    def test_all_change_delete_decorators(self):
        """
        Test that all Model's change_link_decorator (or delete)
        point to the correct url and have the correct title.
        - Also checks that all *_decorator methods of each model are @configurable
          (if they are Configurable at all)
        """
        num_models = 0
        num_change_decorators = 0
        num_delete_decorators = 0
        for model_class, model_admin, decorators in self.get_model_decorators():
            app_label, model_name = model_class._meta.app_label, model_class._meta.model_name
            ch_dl = {"change_link_decorator", "delete_link_decorator"} & set(decorators)
            if ch_dl:
                ch_dl = sorted(ch_dl)
                num_models += 1
                cl = self.get_changelist(app_label, model_name)
                if isinstance(model_admin, Configurable):
                    with self.subTest(klass=model_class.__name__):
                        registered_decorators = sorted(
                            d for d in cl.get_all_possible_columns()
                            if d.endswith("_decorator")
                        )
                        self.assertEqual(
                            decorators,
                            registered_decorators,
                            f"Missing @configurable on {model_class.__name__} decorators: "
                            + ", ".join(sorted(set(decorators) - set(registered_decorators)))
                        )
                    cl.set_columns(ch_dl)
                with self.subTest(klass=model_class.__name__):
                    row = cl.rows_html[0]
                    pk = self.get_soup(row["action-checkbox"]).find("input").attrs["value"]
                    for deco in ch_dl:
                        a = self.get_soup(row[deco]).find("a")
                        if deco.startswith("change"):
                            num_change_decorators += 1
                            self.assertEqual(
                                reverse(f"admin:{app_label}_{model_name}_change", args=(pk,)),
                                a.attrs["href"]
                            )
                            self.assertEqual("show", a.text)
                            self.assertEqual("Show", cl.get_header(deco).title)
                        else:
                            num_delete_decorators += 1
                            self.assertEqual(
                                reverse(f"admin:{app_label}_{model_name}_delete", args=(pk,)),
                                a.attrs["href"]
                            )
                            self.assertEqual("delete", a.text)
                            self.assertEqual("Delete", cl.get_header(deco).title)
        self.assertGreaterEqual(num_models, 17)
        self.assertGreaterEqual(num_change_decorators, 15)
        self.assertGreaterEqual(num_delete_decorators, 12)

    def get_label_deco(self, model: models.Model, filename: str):
        label_type = None
        for type, model_class in LABEL_TYPE_TO_MODEL.items():
            if isinstance(model, model_class):
                label_type = type
        if not label_type:
            raise AssertionError(f"No labels for {model.__class__.__name__}")

        nomcheck_class = ""
        nomcheck_data = ""
        if isinstance(model, Individual) and not model.species.nomenclature_checked:
            nomcheck_class = " nomenclature-unchecked"
            nomcheck_data = 'data-confirm-text="The nomenclature of the species has not yet been validated" '

        filename = valid_filename(filename)
        label_items = []
        for label in LabelDefinition.objects.filter(type=label_type):
            label_items.append(
                f"""<a class="label-link{nomcheck_class}" {nomcheck_data}href="/en/labels/{label_type}/{label.pk}/{model.pk}?filename={filename}&amp;format=auto">{label.display_name}</a>"""
            )

        if len(label_items) == 0:
            raise NotImplementedError

        elif len(label_items) == 1:
            return label_items[0]

        else:
            label_items = "\n".join(f"<li>{i}</li>" for i in label_items)
            return f"""<div class="css-dropdown label-select">
<a href="">select label</a>
<ul class="css-dropdown-list">
{label_items}
</ul>
</div>"""

    def test_decorators_garden(self):
        cl = self.get_changelist("botman", "botanicgarden")
        cl.set_columns([
            "change_link_decorator",
            "delete_link_decorator",
            "bgci_link_decorator",
            "email_link_decorator",
            "website_link_decorator",
            "label_link_decorator",
        ])

        cl.assert_rows_list([
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 1"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 1"))),
                "-",
                "-",
                "-",
                self.get_label_deco(BotanicGarden.objects.get(name="Garden 1"), "Garden 1"),
            ],
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 2"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 2"))),
                '<a href="https://gardensearch.bgci.org/garden/1001" target="_blank">1001</a>',
                '<a href="mailto:garden1@example.com">garden1@example.com</a>',
                '<a href="https://garden1.com" target="_blank">garden1.com</a>',
                self.get_label_deco(BotanicGarden.objects.get(name="Garden 2"), "Garden 2"),
            ],
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 3"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 3"))),
                '<a href="https://gardensearch.bgci.org/garden/1002" target="_blank">1002</a>',
                '<a href="mailto:garden2@example.com">garden2@example.com</a>',
                '<a href="https://garden2.com" target="_blank">garden2.com</a>',
                self.get_label_deco(BotanicGarden.objects.get(name="Garden 3"), "Garden 3"),
            ],
        ], html=True)

    def test_decorators_bgci_garden(self):
        cl = self.get_changelist("botman", "bgcigarden")
        cl.set_columns(["bgci_link_decorator", "email_link_decorator"])
        cl.assert_rows_list([
            ['<a href="https://gardensearch.bgci.org/garden/23" target="_blank">website</a>', '<a href="mailto:garden@example.com">garden@example.com</a>'],
            ['<a href="https://gardensearch.bgci.org/garden/24" target="_blank">website</a>', "-"],
        ], html=True)

    def test_decorators_external_catalogs(self):
        cl = self.get_changelist("botman", "externalcatalog")
        cl.set_columns([
            "delete_link_decorator",
            "garden_link_decorator",
        ])
        garden1 = BotanicGarden.objects.get(name="Garden 1")
        garden2 = BotanicGarden.objects.get(name="Garden 2")
        cl.assert_rows_list([
            [
                delete_link_decorator(ExternalCatalog.objects.get(garden=garden2)),
                change_link_decorator(garden2, garden2),
            ],
            [
                delete_link_decorator(ExternalCatalog.objects.get(garden=garden1)),
                change_link_decorator(garden1, garden1),
            ]
        ], html=True)

    def test_decorators_dispatch(self):
        cl = self.get_changelist("entrybook", "dispatch")
        cl.set_columns([
            "change_link_decorator",
            "individual_link_decorator",
            "label_link_decorator",
        ])
        dispatch1 = Dispatch.objects.get(dispatch_number=10)
        dispatch2 = Dispatch.objects.get(dispatch_number=11)
        indi1 = Individual.objects.get(accession_number=1000)
        indi2 = Individual.objects.get(accession_number=1001)
        garden1 = BotanicGarden.objects.get(name="Garden 1")
        garden2 = BotanicGarden.objects.get(name="Garden 2")
        cl.assert_rows_list([
            [
                change_link_decorator(dispatch1),
                change_link_decorator(indi1, indi1),
                self.get_label_deco(garden1, garden1.name),
            ],
            [
                change_link_decorator(dispatch2),
                change_link_decorator(indi2, indi2),
                self.get_label_deco(garden2, garden2.name),
            ],
        ], html=True)

    def test_decorators_entry(self):
        cl = self.get_changelist("entrybook", "entry")
        cl.set_columns([
            "change_link_decorator",
            "delete_link_decorator",
            "etikett_link_decorator",
        ])
        entry1 = Entry.objects.get(accession_number=10)
        cl.assert_rows_list([
            [
                change_link_decorator(entry1),
                delete_link_decorator(entry1),
                self.get_label_deco(entry1, entry1.id_name_generated),
            ],
        ], html=True)

    def test_decorators_individual(self):
        #self.dump_decorators(Individual)
        indis = list(Individual.objects.all())
        species = list(Species.objects.all())
        deps = list(Department.objects.all())
        terris = list(Territory.objects.all())
        outpls = list(Outplanting.objects.all())
        # make sure spaces are converted to &nbsp;
        deps[0].code = "D 1"
        deps[0].save()
        # have an individual with two departments/territories
        Outplanting.objects.create(
            individual=indis[1],
            department=deps[1],
            date="2020-01-01",
            location=geos.Point(88, 99)
        )
        indis[1].calc_outplantings()
        # geo coords
        indis[0].found_coordinates = geos.Point(23, 42)
        indis[0].save()
        outpls[4].location = geos.Point(66, 77)
        outpls[4].save()

        cl = self.get_changelist("individuals", "individual")
        cl.set_columns([
            "change_link_decorator",
            "departments_decorator",
            "etikett_link_decorator",
            "found_coordinates_decorator",
            "locations_decorator",
            "nomenclature_checked_decorator",
            "species_link_decorator",
            "territories_decorator",
        ])
        cl.assert_rows_list([
            [
                change_link_decorator(indis[0]),
                change_link_decorator(deps[0], mark_safe(deps[0].full_code.replace(" ", "&nbsp;")), title=deps[0].name, no_pen=True),
                self.get_label_deco(indis[0], indis[0].ipen_generated),
                """<a href="https://www.openstreetmap.org/directions?from=42.0%2C23.0#map=19/42.0/23.0" target="_blank" title="longitude: 23.0, latitude: 42.0">23.0/42.0</a>""",
                "-",
                """<span class="icon-no"></span>""",
                change_link_decorator(species[0], species[0].full_name_generated, no_pen=True),
                change_link_decorator(terris[0], terris[0].code, title=terris[0].name, no_pen=True),
            ],
            [
                change_link_decorator(indis[1]),
                "{} <br/>\n{}".format(
                    change_link_decorator(deps[0], mark_safe(deps[0].full_code.replace(" ", "&nbsp;")), title=deps[0].name, no_pen=True),
                    change_link_decorator(deps[1], deps[1].full_code, title=deps[1].name, no_pen=True),
                ),
                self.get_label_deco(indis[1], indis[1].ipen_generated),
                "-",
                """<a href="https://www.openstreetmap.org/directions?from=77.0%2C66.0#map=19/77.0/66.0" target="_blank" title="longitude: 66.0, latitude: 77.0">66.0/77.0, <a href="https://www.openstreetmap.org/directions?from=81.0%2C88.0#map=19/81.0/88.0" target="_blank" title="longitude: 88.0, latitude: 81.0">88.0/81.0</a></a>""",
                """<span class="icon-no"></span>""",
                change_link_decorator(species[1], species[1].full_name_generated, no_pen=True),
                "{} <br/>\n{}".format(
                    change_link_decorator(terris[0], terris[0].code, title=terris[0].name, no_pen=True),
                    change_link_decorator(terris[1], terris[1].code, title=terris[1].name, no_pen=True),
                ),
            ],
            [
                change_link_decorator(indis[2]),
                change_link_decorator(deps[1], deps[1].full_code, title=deps[1].name, no_pen=True),
                self.get_label_deco(indis[2], indis[2].ipen_generated),
                "-",
                "-",
                """<span class="icon-no"></span>""",
                change_link_decorator(species[2], species[2].full_name_generated, no_pen=True),
                change_link_decorator(terris[1], terris[1].code, title=terris[1].name, no_pen=True),
            ],
            [
                change_link_decorator(indis[3]),
                "-",
                self.get_label_deco(indis[3], indis[3].ipen_generated),
                "-",
                "-",
                """<span class="icon-no"></span>""",
                change_link_decorator(species[2], species[2].full_name_generated, no_pen=True),
                "-",
            ],
        ], html=True)

    def test_decorators_outplanting(self):
        indis = list(Individual.objects.all())
        species = list(Species.objects.all())
        deps = list(Department.objects.all())
        terris = list(Territory.objects.all())
        outpls = list(Outplanting.objects.all())
        outpls[2].location = geos.Point(23, 42)
        outpls[2].save()

        cl = self.get_changelist("individuals", "outplanting")
        cl.set_columns([
            "change_link_decorator",
            "department_decorator",
            "department_full_decorator",
            "individual_link_decorator",
            "label_decorator",
            "location_decorator",
            "species_decorator",
            "territory_decorator",
        ])
        cl.assert_rows_list([
            [
                change_link_decorator(outpls[0]),
                change_link_decorator(deps[0], deps[0].code, title=deps[0].name, no_pen=True),
                change_link_decorator(deps[0], deps[0].full_code, title=deps[0].name, no_pen=True),
                change_link_decorator(indis[0], indis[0].ipen_generated, no_pen=True),
                self.get_label_deco(outpls[0], outpls[0].full_name_generated),
                "-",
                change_link_decorator(species[0], species[0].full_name_generated, no_pen=True),
                change_link_decorator(terris[0], terris[0].name_generated, no_pen=True),
            ],
            [
                change_link_decorator(outpls[1]),
                change_link_decorator(deps[0], deps[0].code, title=deps[0].name, no_pen=True),
                change_link_decorator(deps[0], deps[0].full_code, title=deps[0].name, no_pen=True),
                change_link_decorator(indis[1], indis[1].ipen_generated, no_pen=True),
                self.get_label_deco(outpls[1], outpls[1].full_name_generated),
                "-",
                change_link_decorator(species[1], species[1].full_name_generated, no_pen=True),
                change_link_decorator(terris[0], terris[0].name_generated, no_pen=True),
            ],
            [
                change_link_decorator(outpls[2]),
                change_link_decorator(deps[1], deps[1].code, title=deps[1].name, no_pen=True),
                change_link_decorator(deps[1], deps[1].full_code, title=deps[1].name, no_pen=True),
                change_link_decorator(indis[2], indis[2].ipen_generated, no_pen=True),
                self.get_label_deco(outpls[2], outpls[2].full_name_generated),
                """<a href="https://www.openstreetmap.org/directions?from=42.0%2C23.0#map=19/42.0/23.0" target="_blank" title="longitude: 23.0, latitude: 42.0">23.0/42.0</a>""",
                change_link_decorator(species[2], species[2].full_name_generated, no_pen=True),
                change_link_decorator(terris[1], terris[1].name_generated, no_pen=True),
            ],
        ], html=True, limit_rows=3)
