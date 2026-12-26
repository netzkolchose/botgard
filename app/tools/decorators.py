from typing import Optional, Any

from django.urls import reverse
from django.db import models
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _


def change_link_decorator(model: models.Model, text: Optional[Any] = None):
    appname = model._meta.app_label
    modelname = model._meta.model_name
    url = reverse(f"admin:{appname}_{modelname}_change", args=(model.pk, ))
    if text is not None:
        text = str(text)
    return format_html('<a class="changelink" href="{}">{}</a>', url, text)


def delete_link_decorator(model: models.Model):
    appname = model._meta.app_label
    modelname = model._meta.model_name
    url = reverse(f"admin:{appname}_{modelname}_delete", args=(model.pk, ))
    return format_html('<a class="deletelink" href="{}">{}</a>', url, _('show'))


def email_decorator(email: Optional[str]):
    if not email:
        return "-"
    return format_html('<a href="mailto:{}">{}</a>', email, email[:75])
