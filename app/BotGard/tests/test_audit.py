from weasyprint.css.validation.properties import content

from .base import *

class TestAudit(TestBase):

    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        fixtures.create_test_fixtures()

    def test_individual_species_audit(self):
        self.login("User1")

        Individual.objects.filter(accession_number=1000).update(species_comment="It's definitely Species 1")
        indi = Individual.objects.get(accession_number=1000)
        cf = self.get_changeform("individuals", "individual", indi.pk)
        # make sure, the audit widget is not displayed
        self.assertIsNone(cf.soup.find("div", {"class": "species-audit-widget"}))
        cf.save()

        indi.refresh_from_db()
        self.assertIsNone(indi.species_audit)

        # -- User1 changes species --
        cf.save({
            "species": Species.objects.get(species="Species 2").full_name_generated,
        })
        self.assertIsNotNone(cf.soup.find("div", {"class": "species-audit-widget"}))

        indi.refresh_from_db()
        # pprint.pprint(indi.species_audit)
        today = timezone.now().date().isoformat()
        self.assertEqual(
            [
                {
                    'date': today,
                    'species': 'Genus 1 Species 1 Baill.',
                    'species_pk': Species.objects.get(species="Species 1").pk,
                    'user': None,
                    'user_pk': None,
                    'literature': None,
                    'literature_pk': None,
                    'comment': "It's definitely Species 1",
                },
                {
                    'date': today,
                    'species': 'Genus 1 Species 2 A. Cunn.',
                    'species_pk': Species.objects.get(species="Species 2").pk,
                    'user': 'User1',
                    'user_pk': User.objects.get(username="User1").pk,
                    'literature': None,
                    'literature_pk': None,
                    'comment': None,  # comment was not changed so it's not logged
                }
            ],
            indi.species_audit
        )

        # -- User3 changes species back --
        self.login("User3")
        cf = self.get_changeform("individuals", "individual", indi.pk)
        cf.save({
            "species": Species.objects.get(species="Species 1").full_name_generated,
            "literature": Literature.objects.get(title="Title 1").full_name_generated,
            "species_comment": "I'm sure it's Species 1",
        })

        indi.refresh_from_db()
        self.assertEqual(
            [
                {
                    'date': today,
                    'species': 'Genus 1 Species 1 Baill.',
                    'species_pk': Species.objects.get(species="Species 1").pk,
                    'user': None,
                    'user_pk': None,
                    'literature': None,
                    'literature_pk': None,
                    'comment': "It's definitely Species 1",
                },
                {
                    'date': today,
                    'species': 'Genus 1 Species 2 A. Cunn.',
                    'species_pk': Species.objects.get(species="Species 2").pk,
                    'user': 'User1',
                    'user_pk': User.objects.get(username="User1").pk,
                    'literature': None,
                    'literature_pk': None,
                    'comment': None,
                },
                {
                    'date': today,
                    'species': 'Genus 1 Species 1 Baill.',
                    'species_pk': Species.objects.get(species="Species 1").pk,
                    'user': 'User3',
                    'user_pk': User.objects.get(username="User3").pk,
                    'literature': "1984. \"Title 1\"",
                    'literature_pk': Literature.objects.get(title="Title 1").pk,
                    'comment': 'I\'m sure it\'s Species 1',
                },
            ],
            indi.species_audit
        )

        # -- User2 changes species but provides different username and date --
        # ALSO: check that seed admin also adds to the audit
        cf = self.get_changeform("individuals", "seed", indi.pk)
        cf.save({
            "species": Species.objects.get(species="Species 3").full_name_generated,
            "species_checked_by": "Bob Dobbs",
            "species_checked_date": "2030-01-01",
            "literature": Literature.objects.get(title="Title 2").full_name_generated,
            "species_comment": "No, it's Species 3!",
        })

        expected_species_audit = [
            {
                'date': today,
                'species': 'Genus 1 Species 1 Baill.',
                'species_pk': Species.objects.get(species="Species 1").pk,
                'user': None,
                'user_pk': None,
                'literature': None,
                'literature_pk': None,
                'comment': "It's definitely Species 1",
            },
            {
                'date': today,
                'species': 'Genus 1 Species 2 A. Cunn.',
                'species_pk': Species.objects.get(species="Species 2").pk,
                'user': 'User1',
                'user_pk': User.objects.get(username="User1").pk,
                'literature': None,
                'literature_pk': None,
                'comment': None,
            },
            {
                'date': today,
                'species': 'Genus 1 Species 1 Baill.',
                'species_pk': Species.objects.get(species="Species 1").pk,
                'user': 'User3',
                'user_pk': User.objects.get(username="User3").pk,
                'literature': "1984. \"Title 1\"",
                'literature_pk': Literature.objects.get(title="Title 1").pk,
                'comment': 'I\'m sure it\'s Species 1',
            },
            {
                'date': "2030-01-01",
                'species': 'Genus 2 Species 3 C. Morren',
                'species_pk': Species.objects.get(species="Species 3").pk,
                'user': 'Bob Dobbs',
                'user_pk': None,
                'literature': '"Title 2" Plants of the Moon, vol. 23',
                'literature_pk': Literature.objects.get(title="Title 2").pk,
                'comment': 'No, it\'s Species 3!',
            }
        ]
        indi.refresh_from_db()
        self.assertEqual(
            expected_species_audit,
            indi.species_audit
        )

        # -- save without changes --
        cf = self.get_changeform("individuals", "individual", indi.pk)
        cf.save()
        indi.refresh_from_db()
        self.assertEqual(
            expected_species_audit,
            indi.species_audit
        )

        # -- also check widget rendering --
        cf = self.get_changeform("individuals", "individual", indi.pk)
        div = cf.soup.find("div", {"class": "species-audit-widget"})
        self.assertIsNotNone(div, "Missing SpeciesAuditWidget in changeform")
        rows = []
        for row in div.find("tbody").find_all("tr"):
            rows.append([
                td.find("input").attrs["value"] if td.find("input") else td.find("span").text
                for td in row.find_all("td")
            ])
        #pprint.pprint(rows)
        self.assertEqual(
            [
                ['Genus 1 Species 1 Baill.', '-', today, '-', "It's definitely Species 1"],
                ['Genus 1 Species 2 A. Cunn.', 'User1', today, '-', '-'],
                ['Genus 1 Species 1 Baill.', 'User3', today, '1984. "Title 1"', "I'm sure it's Species 1"],
                ['Genus 2 Species 3 C. Morren', 'Bob Dobbs', '2030-01-01',
                 '"Title 2" Plants of the Moon, vol. 23', "No, it's Species 3!"],
            ],
            rows
        )

    def test_individual_outplanting_audit_method(self):
        D1 = Department.objects.get(code="D1")
        indi = Individual.objects.get(accession_number=1000)
        self.assertIsNone(indi.outplanting_audit)

        old_data = indi.get_outplantings_data()
        indi.store_outplantings_audit(old_data)
        self.assertIsNone(indi.outplanting_audit)

        o = indi.outplanting_set.first()
        o.comment = "Inventory"
        o.inventory_date = "2123-01-01"
        o.save()
        indi.store_outplantings_audit(old_data)
        today = timezone.now().date().isoformat()
        self.assertEqualNice(
            [
                {
                    'date': today,
                    'user': "-",
                    'user_pk': None,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'location': None, 'seeded_date': None, 'date': None,
                            'inventory_date': None,
                            'plant_died': None,
                            'comment': None,
                        }
                    ],
                },
                {
                    'date': today,
                    'user': '-',
                    'user_pk': None,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'location': None, 'seeded_date': None, 'date': None,
                            'inventory_date': '2123-01-01',
                            'plant_died': None,
                            'comment': 'Inventory'
                        }
                    ],
                }
            ],
            indi.outplanting_audit,
        )

    def test_individual_outplanting_audit(self):
        self.login("User1")

        D1, D2, D3 = (
            Department.objects.get(code=code)
            for code in ("D1", "D2", "D3")
        )
        indi = Individual.objects.get(accession_number=1000)

        cf = self.get_changeform("individuals", "individual", indi.pk)
        cf.assert_data({
            "outplanting_set-0-department": str(D1.pk),
            "outplanting_set-0-location": "",
            "outplanting_set-0-seeded_date": "",
            "outplanting_set-0-date": "",
            "outplanting_set-0-inventory_date": "",
            "outplanting_set-0-plant_died": "",
            "outplanting_set-0-comment": "",
        })

        # no change
        cf.save()
        indi.refresh_from_db()
        self.assertIsNone(indi.outplanting_audit)

        # change something in outpl 0
        cf.save({
            "outplanting_set-0-inventory_date": "2020-01-01",
            "outplanting_set-0-location": '{ "type": "Point", "coordinates": [ 0.0, 0.0 ] }',
        })
        today = timezone.now().date().isoformat()
        indi.refresh_from_db()
        self.assertEqualNice(
            [
                {
                    'date': today,
                    'user': "-",
                    'user_pk': None,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'location': None, 'seeded_date': None, 'date': None,
                            'inventory_date': None,
                            'plant_died': None,
                            'comment': None,
                        }
                    ],
                },
                {
                    'date': today,
                    'user': 'User1', 'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'comment': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                        },
                    ],
                }
            ],
            indi.outplanting_audit,
        )

        # add new outplanting
        cf.save({
            "outplanting_set-TOTAL_FORMS": 2,
            "id_outplanting_set-1-id": "",
            "id_outplanting_set-1-individual": str(indi.pk),
            "outplanting_set-1-department": str(D2.pk),
            "outplanting_set-1-date": "2022-01-01",
            "outplanting_set-1-inventory_date": "2023-02-03",
            "outplanting_set-1-comment": "new plant layer",
        })
        cf.assert_data({
            "outplanting_set-0-department": str(D1.pk),
            "outplanting_set-0-location": '{ "type": "Point", "coordinates": [ 0.0, 0.0 ] }',
            "outplanting_set-0-seeded_date": "",
            "outplanting_set-0-date": "",
            "outplanting_set-0-inventory_date": "2020-01-01",
            "outplanting_set-0-plant_died": "",
            "outplanting_set-0-comment": "",
            "outplanting_set-1-department": str(D2.pk),
            "outplanting_set-1-seeded_date": "",
            "outplanting_set-1-date": "2022-01-01",
            "outplanting_set-1-inventory_date": "2023-02-03",
            "outplanting_set-1-plant_died": "",
            "outplanting_set-1-comment": "new plant layer",
        })

        indi.refresh_from_db()
        self.assertEqual(
            [
                {
                    'date': today,
                    'user': "-",
                    'user_pk': None,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'location': None, 'seeded_date': None, 'date': None,
                            'inventory_date': None,
                            'plant_died': None,
                            'comment': None,
                        }
                    ],
                },
                {
                    'date': today,
                    'user': 'User1', 'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                            'comment': None,
                        },
                    ]
                },
                {
                    'date': today,
                    'user': 'User1',
                    'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                            'comment': None,
                        },
                        {
                            'pk': indi.outplanting_set.order_by("pk")[1].pk,
                            'date': '2022-01-01',
                            'location': None,
                            'department': str(D2),
                            'department_pk': D2.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2023-02-03',
                            'comment': 'new plant layer',
                        }
                    ],
                }
            ],
            indi.outplanting_audit,
        )

        # change through Outplanting changeform
        cf = self.get_changeform("individuals", "outplanting", pk=indi.outplanting_set.order_by("pk")[1].pk)
        cf.save({
            "inventory_date": "2024-05-06"
        })

        indi.refresh_from_db()
        self.assertEqual(
            [
                {
                    'date': today,
                    'user': "-",
                    'user_pk': None,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'location': None, 'seeded_date': None, 'date': None,
                            'inventory_date': None,
                            'plant_died': None,
                            'comment': None,
                        }
                    ],
                },
                {
                    'date': today,
                    'user': 'User1', 'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                            'comment': None,
                        },
                    ]
                },
                {
                    'date': today,
                    'user': 'User1',
                    'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                            'comment': None,
                        },
                        {
                            'pk': indi.outplanting_set.order_by("pk")[1].pk,
                            'date': '2022-01-01',
                            'location': None,
                            'department': str(D2),
                            'department_pk': D2.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2023-02-03',
                            'comment': 'new plant layer',
                        }
                    ],
                },
                {
                    'date': today,
                    'user': 'User1',
                    'user_pk': User.objects.get(username="User1").pk,
                    'outplantings': [
                        {
                            'pk': indi.outplanting_set.order_by("pk")[0].pk,
                            'date': None,
                            'department': str(D1),
                            'department_pk': D1.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2020-01-01',
                            'location': [0., 0.],
                            'comment': None,
                        },
                        {
                            'pk': indi.outplanting_set.order_by("pk")[1].pk,
                            'date': '2022-01-01',
                            'location': None,
                            'department': str(D2),
                            'department_pk': D2.pk,
                            'plant_died': None, 'seeded_date': None,
                            'inventory_date': '2024-05-06',
                            'comment': 'new plant layer',
                        }
                    ],
                }
            ],
            indi.outplanting_audit,
        )