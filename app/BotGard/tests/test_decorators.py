from tools.decorators import change_link_decorator, delete_link_decorator
from .base import *

class TestDecorators(TestBase):

    @classmethod
    def setUpTestData(cls):
        create_test_fixtures()

    def setUp(self):
        self.login("User1")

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
        label1 = LabelDefinition.objects.get(id_name="A1")
        label2 = LabelDefinition.objects.get(id_name="A2")

        def get_label_deco(g: BotanicGarden):
            name = g.name.replace(" ", "_")
            return f"""<div class="css-dropdown label-select">
<a href="">select label</a>
<ul class="css-dropdown-list">
<li><a class="label-link" href="/en/labels/garden/{label1.pk}/{g.pk}?filename={name}&amp;format=auto" title="">{label1.display_name}</a></li>
<li><a class="label-link" href="/en/labels/garden/{label2.pk}/{g.pk}?filename={name}&amp;format=auto" title="">{label2.display_name}</a></li>
</ul>
</div>"""
        cl.assert_rows_list([
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 1"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 1"))),
                "-",
                "-",
                "-",
                get_label_deco(BotanicGarden.objects.get(name="Garden 1")),
            ],
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 2"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 2"))),
                '<a href="https://gardensearch.bgci.org/garden/1001" target="_blank">1001</a>',
                '<a href="mailto:garden1@example.com">garden1@example.com</a>',
                '<a href="https://garden1.com" target="_blank">garden1.com</a>',
                get_label_deco(BotanicGarden.objects.get(name="Garden 2")),
            ],
            [
                str(change_link_decorator(BotanicGarden.objects.get(name="Garden 3"))),
                str(delete_link_decorator(BotanicGarden.objects.get(name="Garden 3"))),
                '<a href="https://gardensearch.bgci.org/garden/1002" target="_blank">1002</a>',
                '<a href="mailto:garden2@example.com">garden2@example.com</a>',
                '<a href="https://garden2.com" target="_blank">garden2.com</a>',
                get_label_deco(BotanicGarden.objects.get(name="Garden 3")),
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
