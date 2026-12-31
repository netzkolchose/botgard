import os
import datetime
import time
from typing import Optional
from pathlib import Path

from django.db import models
from django.conf import settings
from django.urls import reverse
from django.utils.html import escape
from django.utils.translation import gettext_lazy as _
from django.utils.safestring import mark_safe


class SeedCatalogManager(models.Manager):

    def latest_catalog(self) -> Optional["SeedCatalog"]:
        """Return the instance of the newest SeedCatalog"""
        return SeedCatalog.objects.order_by("-pk").first()

    def latest_editable_catalog(self) -> Optional["SeedCatalog"]:
        """Return the instance of the newest SeedCatalog, iff it is not finalized"""
        cat = SeedCatalog.objects.order_by("-pk").first()
        if not cat or cat.is_finalized:
            return None
        return cat


class SeedCatalog(models.Model):
    objects = SeedCatalogManager()

    class Meta:
        verbose_name = _('seed catalog')
        verbose_name_plural = _('seed catalogs')
        permissions = (("can_finalize_catalog", _("can finalize a seed catalog")),)
        ordering = ("-release_date",)

    _id_field = "release_date"

    # validity and creation dates
    release_date = models.DateField(verbose_name=_('release date'), blank=False, null=False)
    valid_until_date = models.DateField(verbose_name=_('valid until'), blank=True, null=True)
    is_finalized = models.BooleanField(verbose_name=_("finalized"), default=False, editable=False)

    # text parts
    title = models.TextField(verbose_name=_('Title of catalog'))
    title_sub = models.TextField(verbose_name=_('Sub-title of catalog'), null=True, blank=True)

    copyright_note = models.TextField(verbose_name=_('copyright note'), max_length=10000,
                                      blank=True, help_text=_('LaTeX syntax allowed'))
    preface = models.TextField(verbose_name=_('preface'), max_length=10000, blank=True,
                               help_text=_('LaTeX syntax allowed'))
    notes = models.TextField(verbose_name=_('notes'), max_length=10000, blank=True,
                             help_text=_('LaTeX syntax allowed'))

    # connections to seeds/individuals
    seed = models.ManyToManyField('individuals.Individual', verbose_name=_('seed'), blank=True)

    debug_output = models.TextField(verbose_name=_("debug output"), editable=False, blank=True, default="")

    @property
    def pdf_filename(self) -> Path:
        return Path(settings.MEDIA_ROOT) / f"pdf/catalog/catalog-{self.pk}.pdf"

    @property
    def pdf_url(self) -> str:
        return f"{settings.MEDIA_URL}/pdf/catalog/{self.pdf_filename.name}"

    def __str__(self):
        return '%s %d %s' % (_('seed catalog'), self.pk, self.release_date)
    __str__.admin_order_field = 'release_date'

    def manage_seed_decorator(self):
        url = reverse("seedcatalog:edit_seeds", args=(self.pk,))
        if self.is_finalized:
            return mark_safe(_("finalized") + ' <a href="%s">%s</a>' % (
                url,
                _("(%d seeds in catalog)") % self.seed.count(),
            ))
        return mark_safe('<a href="%s">%s</a>' % (url, _('Edit %d seeds in catalog') % self.seed.count()))
    manage_seed_decorator.short_description = _('Edit seeds in catalog')
    manage_seed_decorator.exclude_csv = True

    def pdf_file_decorator(self):
        fn = self.pdf_filename
        if fn.is_file():
            html = '<a href="%s?%s">%s (%s)</a>' % (
                self.pdf_url,
                datetime.datetime.now().isoformat(),
                fn.name,
                datetime.datetime.fromtimestamp(fn.stat().st_mtime).replace(microsecond=0).isoformat(),
            )
        else:
            html = _("not yet created")
        return mark_safe(html)
    pdf_file_decorator.short_description = 'PDF'
    pdf_file_decorator.exclude_csv = True

    def generate_catalog_decorator(self):
        url = reverse("seedcatalog:render", args=(self.pk, ))
        return mark_safe('<a href="%s">%s</a>' % (url, _("generate catalog")))
    generate_catalog_decorator.short_description = _('create')
    generate_catalog_decorator.exclude_csv = True

    def create_duplicate(self):
        """Create a clone of the current catalog
        Returns the new instance"""
        today = datetime.date.today()
        cat = SeedCatalog.objects.create(
            release_date=today,
            valid_until_date=today,
            is_finalized=False,
            title=self.title,
            title_sub=self.title_sub,
            copyright_note=self.copyright_note,
            preface=self.preface,
            notes=self.notes,
        )
        for seed in self.seed.all():
            cat.seed.add(seed)
        cat.save()
        return cat