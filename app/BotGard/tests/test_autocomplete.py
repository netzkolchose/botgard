from django.contrib.sessions.models import Session

from herbaria.models.specimen import HERBARIUM_SPECIMEN_TYPES
from .base import *
from ..models import PasswordResetCode


class TestAutocomplete(TestBase):
    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        cls.user = UserModel.objects.create_superuser(
            username="User1",
            password=cls.DEFAULT_PASSWORD,
        )
        cls.garden = BotanicGarden.objects.create(
            code="GARD1",
            name="Garden 1",
            created_by=cls.user,
        )
        cls.territory = Territory.objects.create(
            code="T1",
            name="Territory 1",
        )
        cls.department = Department.objects.create(
            code="D1",
            name="Department 1",
            territory=cls.territory,
        )
        cls.families = [
            Family.objects.create(
                family=f"Family{i}",
                genus=f"Genus{i}",
            )
            for i in range(11)
        ]
        Family.objects.create(
            family="Family-Unused",
            genus="Genus-Unused",
        )
        species_names = [
            "chinensis",
            "distichum",
            "esculentus",
            "manihot",
            "alba",
            "cephalonica",
        ]
        cls.species = [
            Species.objects.create(
                family=cls.families[(i // 7) % len(cls.families)],
                species=f"{species_names[i % len(species_names)]}{i}",
            )
            for i in range(50)
        ]
        cls.individuals = [
            Individual.objects.create(
                accession_number=f"{i:04}",
                species=cls.species[i % len(cls.species)],
                ipen_country="NO",
                ipen_transfer_restricted="0",
                ipen_garden_code=cls.garden,
                ipen_accession_number=f"{i}:{i//4}",
                seed_available=True,
                seed_in_stock=False,
            )
            for i in range(30)
        ]
        cls.outplantings = [
            Outplanting.objects.create(
                individual=cls.individuals[i],
                department=cls.department,
                date=f"2000-01-{i+1:02}",
            )
            for i in range(10)
        ]
        cls.herbarium = Herbarium.objects.create(
            name="Herb1",
        )
        cls.specimens = [
            HerbariumSpecimen.objects.create(
                herbarium=cls.herbarium,
                individual=cls.individuals[(i * 3) % len(cls.individuals)],
                collector=cls.user,
                specimen_type=HERBARIUM_SPECIMEN_TYPES[i % len(HERBARIUM_SPECIMEN_TYPES)][0],
            )
            for i in range(9)
        ]

        # -- some fixtures to protect from autocompletion discovery --
        Group.objects.create(name="somegroup")
        LogEntry.objects.create(
            user=cls.user,
            content_type=ContentType.objects.get_for_model(Individual),
            object_id=cls.individuals[0].pk,
            object_repr="some repr",
            action_flag=1,
            change_message="hello",
        )
        PasswordResetCode.objects.create(user=cls.user)
        BookMark.objects.create(user=cls.user, title="the title")
        Note.objects.create(user=cls.user, note="some note")
        PlantImage.objects.create(individual=cls.individuals[0], image="/some/image.png", comment="some comment")
        TableSettings.objects.create(user=cls.user, model="some_model", settings=["some column"])
        KeyValue.objects.create(type="n", key="some_key", value_normal_text="some value")

    def setUp(self):
        self.login("User1")

    def request_autocomplete(self, params: dict) -> dict:
        response = self.client.get(reverse("ajax:model_json") + "?" + urllib.parse.urlencode(params))
        self.assertEqual(200, response.status_code)
        return json.loads(response.content.decode())

    def test_autocomplete_direct_individual(self):
        """
        Autocomplete for model field
        """
        response = self.request_autocomplete({
            "id": "individuals-individual-id_name_generated",
            "term": "ch",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "0000 (Genus0 chinensis0)",
                    "0001 (Genus0 distichum1)",
                    "0006 (Genus0 chinensis6)",
                    "0007 (Genus1 distichum7)",
                    "0012 (Genus1 chinensis12)",
                    "0013 (Genus1 distichum13)",
                    "0018 (Genus2 chinensis18)",
                    "0019 (Genus2 distichum19)",
                    "0024 (Genus3 chinensis24)",
                    "0025 (Genus3 distichum25)"
                ]
            },
            response,
        )

        self.assertEqual(
            {"state": "none", "items": []},
            self.request_autocomplete({
                "id": "individuals-individual-id_name_generated",
                "term": "blub",
            })
        )

    def test_autocomplete_date(self):
        response = self.request_autocomplete({
            "id": "individuals-outplanting-date",
            "term": "0",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "2000-01-01",
                    "2000-01-02",
                    "2000-01-03",
                    "2000-01-04",
                    "2000-01-05",
                    "2000-01-06",
                    "2000-01-07",
                    "2000-01-08",
                    "2000-01-09",
                    "2000-01-10",
                ]
            },
            response,
        )
        response = self.request_autocomplete({
            "id": "individuals-outplanting-date",
            "term": "4",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "one",
                "fk": Outplanting.objects.get(date="2000-01-04").pk,
                "items": [
                    "2000-01-04",
                ]
            },
            response,
        )

    def test_autocomplete_limit_individual_specimen(self):
        """
        autocomplete for individuals iff they are referenced by HerbariumSpecimen.individual
        """
        response = self.request_autocomplete({
            "id": "individuals-individual-id_name_generated",
            "term": "ch",
            "limit": "herbaria-herbariumspecimen-individual",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "0000 (Genus0 chinensis0)",
                    "0006 (Genus0 chinensis6)",
                    "0012 (Genus1 chinensis12)",
                    "0018 (Genus2 chinensis18)",
                    "0024 (Genus3 chinensis24)"
                ]
            },
            response,
        )

    def test_autocomplete_limit_individual_outplanting(self):
        """
        autocomplete for individual fields iff in Outplanting.individual
        """
        self.login("User1")

        response = self.request_autocomplete({
            "id": "individuals-individual-ipen_generated",
            "term": "2",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "NO-0-GARD1-10:2",
                    "NO-0-GARD1-11:2",
                    "NO-0-GARD1-12:3",
                    "NO-0-GARD1-20:5",
                    "NO-0-GARD1-21:5",
                    "NO-0-GARD1-22:5",
                    "NO-0-GARD1-23:5",
                    "NO-0-GARD1-24:6",
                    "NO-0-GARD1-25:6",
                    "NO-0-GARD1-26:6",
                ]
            },
            response,
        )
        response = self.request_autocomplete({
            "id": "individuals-individual-ipen_generated",
            "term": "2",
            "limit": "individuals-outplanting-individual_id",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "NO-0-GARD1-2:0",
                    "NO-0-GARD1-8:2",
                    "NO-0-GARD1-9:2",
                ]
            },
            response,
        )

    def test_autocomplete_limit_individual_family_outplanting(self):
        """
        autocomplete for individual.species.family fields iff in Outplanting.individual
        """
        self.login("User1")

        response = self.request_autocomplete({
            "id": "species-family-family",
            "term": "a",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "Family-Unused",
                    "Family0",
                    "Family1",
                    "Family10",
                    "Family2",
                    "Family3",
                    "Family4",
                    "Family5",
                    "Family6",
                    "Family7",
                ]
            },
            response,
        )
        response = self.request_autocomplete({
            "id": "species-family-family",
            "term": "a",
            "limit": "individuals-outplanting-individual__species__family_id"
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "Family0",
                    "Family1",
                ]
            },
            response,
        )

    def test_autocomplete_limit_family_individual(self):
        """
        autocomplete for Family.genus iff in Individual.species.family
        """
        self.login("User1")

        response = self.request_autocomplete({
            "id": "species-family-genus",
            "term": "Genus",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "Genus-Unused",
                    "Genus0",
                    "Genus1",
                    "Genus10",
                    "Genus2",
                    "Genus3",
                    "Genus4",
                    "Genus5",
                    "Genus6",
                    "Genus7",
                ]
            },
            response,
        )

        response = self.request_autocomplete({
            "id": "species-family-genus",
            "term": "Genus",
            "limit": "individuals-individual-species__family",
        })
        #print(json.dumps(response, indent=4))
        self.assertEqual(
            {
                "state": "many",
                "items": [
                    "Genus0",
                    "Genus1",
                    "Genus2",
                    "Genus3",
                    "Genus4",
                ]
            },
            response,
        )

    def assert_changelist_autocomplete_limits(
            self,
            app_name: str,
            model_name: str,
            expected_autocompletes: dict,
    ):
        """
        Load changelist with all possible columns.
        Assert that the filter widgets have the expected autocomplete settings.
        Also assert that there is no filter widget with a data-ac-limit that is not expected
        """
        cl = self.get_changelist(app_name, model_name)
        cl.set_columns(cl.get_all_possible_columns())
        msg = json.dumps(cl.get_header_autocomplete_settings(), indent=4)
        autocompletes = cl.get_header_autocomplete_settings()
        # check for expected limits
        for key, value in expected_autocompletes.items():
            if value.get("limit") and not value["limit"].endswith("__pk") and not value["limit"].endswith("_id"):
                value = copy.deepcopy(value)
                value["limit"] = f"{value['limit']}_id"
            self.assertEqual(value, autocompletes.get(key), f"For field '{key}', got:\n{msg}")
        # check for unexpected limits
        for key, value in autocompletes.items():
            if value.get("limit"):
                if key not in expected_autocompletes:
                    raise AssertionError(f"Got unexpected autocomplete-limit for field '{key}': {value}, got:\n{msg}")
            else:
                # if it's not a decorator function, expect full app_name-model_name-field id
                if not key.endswith("_decorator"):
                    self.assertEqual(
                        f"{app_name}-{model_name}-{key}",
                        value["id"],
                        f"Unexpected id for field '{key}', got:\n{msg}"
                    )
                # otherwise, expect to at least start with app_name-model_name
                else:
                    if not value["id"].startswith(f"{app_name}-{model_name}-"):
                        raise AssertionError(
                            f"Unexpected beginning of id for field '{key}': {value['id']}, got:\n{msg}"
                        )
                    self.assertNotIn("decorator", value["id"], f"For field '{key}', got:\n{msg}")

    def test_autocomplete_limit_in_changelist_species(self):
        """
        This and all following `test_autocomplete_limit_in_changelist_...` tests
        make sure, that autocomplete for changelist table header filters only
        completes for related objects that are referenced in the specific table.
        By checking the "data-ac-limit" attribute in the autocomplete field.
        """
        self.assert_changelist_autocomplete_limits(
            "species", "species",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "species-species-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "species-species-modified_by"
                },
                "family": {
                    "id": "species-family-full_name_generated",
                    "limit": "species-species-family"
                },
                "family_single": {
                    "id": "species-family-family",
                    "limit": "species-species-family"
                },
                "genus_single": {
                    "id": "species-family-genus",
                    "limit": "species-species-family"
                },
                "literature": {
                    "id": "meta-literature-full_name_generated",
                    "limit": "species-species-literature"
                },
                "literature_distribution": {
                    "id": "meta-literature-full_name_generated",
                    "limit": "species-species-literature_distribution"
                },
                "literature_german_name": {
                    "id": "meta-literature-full_name_generated",
                    "limit": "species-species-literature_german_name"
                },
            }
        )

    def test_autocomplete_limit_in_changelist_individual(self):
        self.assert_changelist_autocomplete_limits(
            "individuals", "individual",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-individual-created_by_id"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-individual-modified_by_id"
                },
                "user": {
                    "id": "auth-user-username",
                    "limit": "individuals-individual-user_id"
                },
                "source": {
                    "id": "botman-botanicgarden-full_name_generated",
                    "limit": "individuals-individual-source_id"
                },
                "family_single": {
                    "id": "species-family-family",
                    "limit": "individuals-individual-species__family_id"
                },
                "species_link_decorator": {
                    "id": "species-species-full_name_generated",
                    "limit": "individuals-individual-species_id"
                },
                "etikett_detail_decorator": {
                    "id": "species-species-area_of_distribution_background",
                    "limit": "individuals-individual-species_id"
                },
                "genus_single": {
                    "id": "species-family-genus",
                    "limit": "individuals-individual-species__family_id"
                },
                "etikett_text_decorator": {
                    "id": "species-species-area_of_distribution_etikettxt",
                    "limit": "individuals-individual-species_id"
                },
                "literature": {
                    "id": "meta-literature-full_name_generated",
                    "limit": "individuals-individual-literature_id"
                },
                "projects_decorator": {
                    "id": "meta-project-full_name_generated",
                    "limit": "individuals-individual-projects__pk"
                },
            }
        )

    def test_autocomplete_limit_in_changelist_outplantings(self):
        self.assert_changelist_autocomplete_limits(
            "individuals", "outplanting",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-outplanting-created_by_id"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-outplanting-modified_by_id"
                },
                "department_decorator": {
                    "id": "individuals-department-code",
                    "limit": "individuals-outplanting-department_id"
                },
                "family_single": {
                    "id": "species-family-family",
                    "limit": "individuals-outplanting-individual__species__family_id"
                },
                "genus_single": {
                    "id": "species-family-genus",
                    "limit": "individuals-outplanting-individual__species__family_id"
                },
                "individual_link_decorator": {
                    "id": "individuals-individual-ipen_generated",
                    "limit": "individuals-outplanting-individual_id"
                },
                "species_decorator": {
                    "id": "species-species-full_name_generated",
                    "limit": "individuals-outplanting-individual__species_id"
                },
                "territory_decorator": {
                    "id": "individuals-territory-code",
                    "limit": "individuals-outplanting-department__territory_id"
                },
                "department_full_decorator": {
                    "id": "individuals-department-full_code",
                    "limit": "individuals-outplanting-department_id"
                }
            }
        )

    def test_autocomplete_limit_in_changelist_herbariumspecimen(self):
        self.assert_changelist_autocomplete_limits(
            "herbaria", "herbariumspecimen",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "herbaria-herbariumspecimen-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "herbaria-herbariumspecimen-modified_by"
                },
                "herbarium": {
                    "id": "herbaria-herbarium-name",
                    "limit": "herbaria-herbariumspecimen-herbarium"
                },
                "collector": {
                    "id": "auth-user-username",
                    "limit": "herbaria-herbariumspecimen-collector"
                },
                "individual_link_decorator": {
                    "id": "individuals-individual-id_name_generated",
                    "limit": "herbaria-herbariumspecimen-individual"
                }
            }
        )

    def test_autocomplete_limit_in_changelist_department(self):
        self.assert_changelist_autocomplete_limits(
            "individuals", "department",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-department-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "individuals-department-modified_by"
                },
                "territory": {
                    "id": "individuals-territory-name_generated",
                    "limit": "individuals-department-territory"
                },
            }
        )

    def test_autocomplete_limit_in_changelist_outgoingorder(self):
        self.assert_changelist_autocomplete_limits(
            "botman", "outgoingorder",
            {
                "user": {
                    "id": "auth-user-username",
                    "limit": "botman-outgoingorder-user"
                },
                "garden_link_decorator": {
                    "id": "botman-botanicgarden-full_name_generated",
                    "limit": "botman-outgoingorder-garden"
                },
                "garden_email_decorator": {
                    "id": "botman-botanicgarden-email",
                    "limit": "botman-outgoingorder-garden"
                },
                "user_email_decorator": {
                    "id": "auth-user-email",
                    "limit": "botman-outgoingorder-user"
                },
                "catalog_date": {
                    "id": "botman-botanicgarden-catalog_date_generated",
                    "limit": "botman-outgoingorder-garden"
                }
            }
        )

    def test_autocomplete_limit_in_changelist_externalcatalog(self):
        self.assert_changelist_autocomplete_limits(
            "botman", "externalcatalog",
            {
                "num_orders_decorator": {
                    "id": "botman-botanicgarden-num_orders_generated",
                    "limit": "botman-externalcatalog-garden"
                },
                "garden_link_decorator": {
                    "id": "botman-botanicgarden-full_name_generated",
                    "limit": "botman-externalcatalog-garden"
                }
            }
        )

    def test_autocomplete_limit_in_changelist_botanicgarden(self):
        self.assert_changelist_autocomplete_limits(
            "botman", "botanicgarden",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "botman-botanicgarden-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "botman-botanicgarden-modified_by"
                },

            }
        )

    def test_autocomplete_limit_in_changelist_entry(self):
        self.assert_changelist_autocomplete_limits(
            "entrybook", "entry",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "entrybook-entry-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "entrybook-entry-modified_by"
                },
                "user": {
                    "id": "auth-user-username",
                    "limit": "entrybook-entry-user"
                },
                "department_decorator": {
                    "id": "individuals-department-code",
                    "limit": "entrybook-entry-department"
                },
                "literature": {
                    "id": "meta-literature-full_name_generated",
                    "limit": "entrybook-entry-literature"
                },
                "projects_decorator": {
                    "id": "meta-project-full_name_generated",
                    "limit": "entrybook-entry-projects__pk"
                },
            }
        )

    def test_autocomplete_limit_in_changelist_dispatch(self):
        self.assert_changelist_autocomplete_limits(
            "entrybook", "dispatch",
            {
                "created_by": {
                    "id": "auth-user-username",
                    "limit": "entrybook-dispatch-created_by"
                },
                "modified_by": {
                    "id": "auth-user-username",
                    "limit": "entrybook-dispatch-modified_by"
                },
                "destination": {
                    "id": "botman-botanicgarden-full_name_generated",
                    "limit": "entrybook-dispatch-destination"
                },
                "transfer_by": {
                    "id": "auth-user-username",
                    "limit": "entrybook-dispatch-transfer_by"
                },
                "individual_link_decorator": {
                    "id": "individuals-individual-id_name_generated",
                    "limit": "entrybook-dispatch-individual"
                },
                "projects_decorator": {
                    "id": "meta-project-full_name_generated",
                    "limit": "entrybook-dispatch-projects__pk"
                }
            }
        )

    def test_autocomplete_individuals_projects(self):
        pro1 = Project.objects.create(abbreviation="PRO1", title="Project One")
        pro2 = Project.objects.create(abbreviation="PRO2", title="Project Two")
        pro3 = Project.objects.create(abbreviation="", title="Number Three")

        self.individuals[1].projects.set([pro1])
        self.individuals[2].projects.set([pro1, pro2])
        self.individuals[3].projects.set([pro3])

        cl = self.get_changelist("individuals", "individual")
        cl.set_columns(["accession_number", "projects_decorator"])

        cl.assert_autocomplete_response(
            "projects__full_name_generated",
            "PRO",
            {
                "state": "many",
                "items": ["(PRO1) Project One", "(PRO2) Project Two"]
            }
        )

        # ---- also check the filters -----

        cl.set_filters({"projects__full_name_generated__icontains": "PRO"})
        cl.assert_rows([
            {"accession_number": "0001", "projects_decorator": "PRO1"},
            {"accession_number": "0002", "projects_decorator": "PRO1, PRO2"},
        ])

        cl.set_filters({"projects__full_name_generated__icontains": "Project"})
        cl.assert_rows([
            {"accession_number": "0001", "projects_decorator": "PRO1"},
            {"accession_number": "0002", "projects_decorator": "PRO1, PRO2"},
        ])

        cl.set_filters({"projects__full_name_generated__icontains": "Three"})
        cl.assert_rows([
            {"accession_number": "0003", "projects_decorator": "Number Three"},
        ])

    def create_search_targets(self, targets: List[str]):
        for target in targets:
            Project.objects.create(abbreviation="", title=target)

    def assert_search_targets(self, query: str, targets: List[str]):
        cl = self.get_changelist("meta", "project")
        response = cl.get_autocomplete_response("title", query)
        response = json.loads(response.content)
        self.assertEqual(
            targets,
            response["items"],
            f"Got:\n{json.dumps(response, indent=2)}"
        )

    def test_autocomplete_multi_word(self):
        self.create_search_targets([
            "Hello World",
            "Straße des 3. Oktobers",
            "Straße des 23. Oktobers",
            "Even\nwith\nlinebreaks",
        ])
        self.assert_search_targets(
            "hello world",
            ["Hello World"],
        )
        self.assert_search_targets(
            "Straße des 23. Oktobers",
            ["Straße des 23. Oktobers"],
        )
        self.assert_search_targets(
            "Straße des Oktobers",
            ["Straße des 23. Oktobers", "Straße des 3. Oktobers"],
        )
        self.assert_search_targets(
            "linebreak",
            ["Even\nwith\nlinebreaks"],
        )

    @skip_if_no_postgres
    def test_autocomplete_natural_sort(self):
        """
        Test searching/filtering for `natural_sort` collation fields
        """
        instances = [
            Dispatch.objects.create(
                destination=self.garden,
                individual=self.individuals[0],
                amount=amount,
                transfer_type="plant",
                transfer_by=self.user,
            )
            for amount in [
                "1 großes Stück",
                "2 große Stücke",
                "3 grosse STÜCKE",
            ]
        ]

        cl = self.get_changelist("entrybook", "dispatch")
        for query in ("groß", "gross", "stück"):
            cl.assert_autocomplete_response(
                "amount",
                query,
                {
                    "state": "many",
                    "items": ["1 großes Stück", "2 große Stücke", "3 grosse STÜCKE"],
                }
            )

        # --- also check changelist filters ---

        for query in ("groß", "gross", "stück"):
            cl.set_filters({"amount__icontains": query})
            cl.assert_rows([
                {"amount": "1 großes Stück"},
                {"amount": "2 große Stücke"},
                {"amount": "3 grosse STÜCKE"},
            ])

    @skip_if_no_postgres
    def test_autocomplete_related_natural_sort(self):
        """
        Test searching/filtering for related model fields with `natural_sort` collation
        """
        self.assertEqual("natural_sort", getattr(Individual.id_name_generated.field, "db_collation", None))

        for i, term in enumerate([
            "1 großes Stück",
            "2 große Stücke",
            "3 grosse STÜCKE",
        ]):
            indi = self.individuals[i]
            indi.accession_number = term
            indi.save()  # overwrites id_name_generated

        HerbariumSpecimen.objects.all().delete()
        for i, indi in enumerate(self.individuals):
            HerbariumSpecimen.objects.create(
                herbarium=self.herbarium,
                individual=indi,
                collector=self.user,
                specimen_type=HERBARIUM_SPECIMEN_TYPES[i % len(HERBARIUM_SPECIMEN_TYPES)][0],
            )

        cl = self.get_changelist("herbaria", "herbariumspecimen")
        for query in ("groß", "gross", "stück"):
            cl.assert_autocomplete_response(
                "individual__id_name_generated",
                query,
                {
                    "state": "many",
                    "items": [
                        self.individuals[0].id_name_generated,
                        self.individuals[1].id_name_generated,
                        self.individuals[2].id_name_generated,
                    ],
                }
            )

        # --- also check changelist filters ---

        for query in ("groß", "gross", "stück"):
            cl.set_filters({"individual__id_name_generated__icontains": query})
            cl.assert_rows([
                {"individual_link_decorator": self.individuals[2].id_name_generated},
                {"individual_link_decorator": self.individuals[1].id_name_generated},
                {"individual_link_decorator": self.individuals[0].id_name_generated},
            ])

    def test_autocomplete_protected_models(self):
        # for each model/field, use a term that *would* find something, if it was not protected
        for id, term in (
            ("auth-user-password", self.user.password[:1]),
            ("auth-permission-codename", Permission.objects.all().first().codename[:1]),
            ("auth-group-name", Group.objects.all().first().name[:1]),
            ("sessions-session-session_key", Session.objects.all().first().session_key[:1]),
            ("admin-logentry-change_message", "hello"),
            ("BotGard-passwordresetcode-code", PasswordResetCode.objects.all().first().code[:1]),
            ("botman-botanicgarden-created_by__password", self.user.password[:1]),
            ("sidebar-bookmark-title", BookMark.objects.all().first().title[:1]),
            ("sidebar-note-note", Note.objects.all().first().note[:1]),
            ("plantimages-plantimage-note", PlantImage.objects.all().first().comment[:1]),
            ("config_tables-tablesettings-model", TableSettings.objects.all().first().model[:1]),
            ("config_app-keyvalue-value_normal_text", KeyValue.objects.filter(type="n").first().value_normal_text[:1]),
        ):
            with self.subTest(id=id, term=term):
                response = self.request_autocomplete({"id": id, "term": term})
                self.assertEqual(
                    {
                        "state": "none",
                        "items": []
                    },
                    response,
                )

    def test_autocomplete_unprotected_models(self):
        """
        Check autocomplete results for things that are *close to* protected but available
        """
        for id, term, expected_items in (
                ("auth-user-username", self.user.username[:1], ["User1"]),
                # __-notation in id is not expanded in autocomplete
                ("botman-botanicgarden-created_by__username", self.user.username[:1], []),
        ):
            with self.subTest(id=id, term=term):
                response = self.request_autocomplete({"id": id, "term": term})
                self.assertEqual(
                    expected_items,
                    response["items"],
                    f"Got:\n{json.dumps(response, indent=2)}",
                )
