import django.forms.fields
from django.db import models, OperationalError
from django import forms
from django.forms import widgets
from django.forms.utils import ErrorList
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext_lazy as __
from django.urls import reverse
from django.templatetags.static import static
from django.utils import timezone
from django.utils.html import format_html, escape
from django.utils.safestring import mark_safe
from django.utils.text import format_lazy
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.conf import settings
from django.contrib.auth import get_user_model

from config_tables.admin import configurable, Configurable
from ajax.autocomplete import AutoCompleteForm
from individuals.models import Individual
from individuals.numbers import get_new_herbarium_specimen_accession_number
from tools.decorators import delete_link_decorator, change_link_decorator
from tools.global_request import get_current_user
from BotGard import BotGardBaseModel


HERBARIUM_SPECIMEN_TYPES = (
    ("plant_generative", format_lazy("{} / {}", _("Plant (generative)"), _("pressed"))),
    ("plant_vegetative", format_lazy("{} / {}", _("Plant (vegetative)"), _("pressed"))),
    ("blossoms", format_lazy("{} / {}", _("Blossoms"), _("pressed"))),
    ("leaves", format_lazy("{} / {}", _("Leaves"), _("pressed"))),
    ("fruits", format_lazy("{} / {}", _("Fruits"), _("pressed"))),
    ("seeds", format_lazy("{} / {}", _("Seeds"), _("pressed"))),

    ("plant_generative_liquid", format_lazy("{} / {}", _("Plant (generative)"), _("liquid"))),
    ("plant_vegetative_liquid", format_lazy("{} / {}", _("Plant (vegetative)"), _("liquid"))),
    ("blossoms_liquid", format_lazy("{} / {}", _("Blossoms"), _("liquid"))),
    ("leaves_liquid", format_lazy("{} / {}", _("Leaves"), _("liquid"))),
    ("fruits_liquid", format_lazy("{} / {}", _("Fruits"), _("liquid"))),
    ("seeds_liquid", format_lazy("{} / {}", _("Seeds"), _("liquid"))),

    ("plant_generative_3d", format_lazy("{} / {}", _("Plant (generative)"), _("3D dried"))),
    ("plant_vegetative_3d", format_lazy("{} / {}", _("Plant (vegetative)"), _("3D dried"))),
    ("blossoms_3d", format_lazy("{} / {}", _("Blossoms"), _("3D dried"))),
    ("leaves_3d", format_lazy("{} / {}", _("Leaves"), _("3D dried"))),
    ("fruits_3d", format_lazy("{} / {}", _("Fruits"), _("3D dried"))),
    ("seeds_3d", format_lazy("{} / {}", _("Seeds"), _("3D dried"))),
)

def get_default_herbarium():
    """
    Return (in this priority):
    - the Herbarium used for the latest created HerbariumSpecimen
    - the first created Herbarium
    - None
    """
    from .herbarium import Herbarium

    newest_specimen = HerbariumSpecimen.objects.all().order_by("-pk").first()
    if newest_specimen is not None:
        return newest_specimen.herbarium

    return Herbarium.objects.all().order_by("pk").first()


class HerbariumSpecimen(BotGardBaseModel(unique_name="herbariumspecimen", custom_properties=True)):

    class Meta:
        verbose_name = _("Specimen")
        verbose_name_plural = _("Specimens")
        ordering = ("collection_date", "herbarium__date_created", "individual__accession_number")

    herbarium = models.ForeignKey(
        to="herbaria.Herbarium",
        on_delete=models.CASCADE,
        db_index=True,
        default=get_default_herbarium,
        related_name="specimens",
    )

    individual = models.ForeignKey(
        verbose_name=_("individual"),
        to="individuals.Individual",
        on_delete=models.CASCADE,
        db_index=True,
        related_name="herbarium_specimens",
    )

    accession_number = models.CharField(
        verbose_name=_("accession #"),
        blank=False, unique=True, db_index=True,
        max_length=30,
        default=get_new_herbarium_specimen_accession_number,
        db_collation="natural_sort" if settings.IS_POSTGRES else None,
    )

    collector = models.ForeignKey(
        verbose_name="Legit",
        help_text=_("Collector"),
        to=get_user_model(),
        on_delete=models.CASCADE,
        default=get_current_user,
        db_index=True,
        related_name="herbarium_collectors",
    )

    collection_date = models.DateField(
        verbose_name=_("Collection date"),
        default=timezone.now,
    )

    specimen_type = models.CharField(
        verbose_name=_("Specimen type"),
        choices=HERBARIUM_SPECIMEN_TYPES,
        default=HERBARIUM_SPECIMEN_TYPES[0][0],
        max_length=32,
        db_index=True,
    )

    comment = models.TextField(
        verbose_name=_("Comment"),
        null=True, blank=True,
        db_index=True,
    )

    @configurable
    def __str__(self):
        return _("Specimen of {}").format(self.individual.id_name_generated)
    __str__.admin_order_field = 'individual.id_name_generated'
    __str__.short_description = _('Specimen')

    def get_label_filename(self) -> str:
        return self.individual.get_label_filename()

    @configurable
    def change_link_decorator(self):
        return change_link_decorator(self)
    change_link_decorator.short_description = _("show")
    change_link_decorator.exclude_csv = True

    @configurable
    def delete_link_decorator(self):
        return delete_link_decorator(self)
    delete_link_decorator.short_description = _("delete")
    delete_link_decorator.exclude_csv = True

    @configurable
    def individual_link_decorator(self):
        return format_html(
            """
            <a href="{}">{}</a> (<a href="{}">{}</a>)
            """,
            reverse("admin:individuals_individual_change", args=(self.individual.pk,)),
            self.individual.accession_number,
            reverse("admin:species_species_change", args=(self.individual.species.pk,)),
            self.individual.species.full_name(with_author=False),
        )
    individual_link_decorator.short_description = _("individual")
    individual_link_decorator.admin_order_field = "individual__id_name_generated"

    @configurable
    def label_link_decorator(self):
        from labels import label_link_decorator
        name = _("Specimen").lower()
        return label_link_decorator(
            label_class="herbarium_specimen",
            object_pk=self.pk,
            filename=f"{name}-{self.pk}",
            nomenclature_unchecked=not self.individual.species.nomenclature_checked,
        )
    label_link_decorator.short_description = _("create label")
    label_link_decorator.exclude_csv = True

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        if not self.individual.has_specimen_generated:
            self.individual.has_specimen_generated = True
            self.individual.save(_no_creation_fields=True)


def create_herbarium_specimen_form_class(
        no_default_specimen_type: bool = False,
        **autocomplete_kwargs,
):
    class HerbariumSpecimenForm(AutoCompleteForm(HerbariumSpecimen, **autocomplete_kwargs)):
        exclude_autocomplete = (
            # There will be only one or a few herbaria, make it more simple to select without typing
            "herbarium",
            # Users are filtered to active users, so don't use autocomplete
            "collector",
        )
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if field := self.fields.get("collector"):
                field.queryset = (
                    get_user_model()
                    .objects.filter(is_active=True, is_staff=True)
                    .order_by("username")
                )
            if no_default_specimen_type:
                if field := self.fields.get("specimen_type"):
                    field.choices = (
                        [("", _("Please select..."))] + list(self.fields["specimen_type"].choices)
                    )
                    field.initial = ""

    return HerbariumSpecimenForm


@receiver(post_delete, sender=HerbariumSpecimen)
def on_herbarium_deleted(sender, instance: HerbariumSpecimen, **kwargs):
    if instance.individual:
        has_specimen = instance.individual.herbarium_specimens.exists()
        if has_specimen != instance.individual.has_specimen_generated:
            instance.individual.has_specimen_generated = has_specimen
            instance.individual.save(_no_creation_fields=True)
