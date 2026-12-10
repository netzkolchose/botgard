from .base import *

from tools.urls import full_url, full_server_url
from tools.relations import get_model_field

class TestTools(TestBase):

    def test_full_server_url(self):
        host = settings.FULL_SERVER_HOST
        self.assertEqual(f"{host}/some/path", full_server_url("some/path"))
        self.assertEqual(f"{host}/some/path", full_server_url("/some/path"))
        self.assertEqual(f"{host}/some/path?query=param", full_server_url("/some/path?query=param"))
        self.assertEqual(f"{host}/some/path", full_server_url("ftp://other-host.com/some/path"))

    def test_get_model_field(self):
        self.assertEqual(
            None,
            get_model_field(Individual, "not_existing")
        )
        self.assertEqual(
            Individual._meta.get_field("ipen_generated"),
            get_model_field(Individual, "ipen_generated")
        )
        self.assertEqual(
            BotanicGarden._meta.get_field("name"),
            get_model_field(Individual, "ipen_garden_code__name")
        )
        self.assertEqual(
            BotanicGarden._meta.get_field("name"),
            get_model_field(Outplanting, "individual__ipen_garden_code__name")
        )
