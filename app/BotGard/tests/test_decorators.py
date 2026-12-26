from labels import valid_filename
from tools.decorators import change_link_decorator, delete_link_decorator
from .base import *

class TestDecorators(TestBase):

    @classmethod
    def setUpTestData(cls):
        create_test_fixtures()

    def setUp(self):
        self.login("User1")

    def get_label_deco(self, model: models.Model, filename: str):
        label_type = None
        for type, model_class in LABEL_TYPE_TO_MODEL.items():
            if isinstance(model, model_class):
                label_type = type
        if not label_type:
            raise AssertionError(f"No labels for {model.__class__.__name__}")

        filename = valid_filename(filename)
        label_items = []
        for label in LabelDefinition.objects.filter(type=label_type):
            label_items.append(
                f"""<a class="label-link" href="/en/labels/{label_type}/{label.pk}/{model.pk}?filename={filename}&amp;format=auto">{label.display_name}</a>"""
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
