from typing import Optional, Any

from django.urls import reverse
from django.db import models
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _


def change_link_decorator(
        model: Optional[models.Model],
        text: Optional[Any] = None,
        title: Optional[str] = None,
        no_pen: bool = False,
):
    if model is None:
        return "-"
    appname = model._meta.app_label
    modelname = model._meta.model_name
    url = reverse(f"admin:{appname}_{modelname}_change", args=(model.pk, ))
    if text is not None:
        text = str(text)
    else:
        text = _("show")
    changelink = ""
    if not no_pen:
        changelink = 'class="changelink" '
    if title:
        title = format_html(' title="{}"', title)
    else:
        title = ""
    return format_html(
        '<a %shref="{}"%s>{}</a>' % (changelink, title),
        url,
        text,
    )


def delete_link_decorator(model: models.Model):
    appname = model._meta.app_label
    modelname = model._meta.model_name
    url = reverse(f"admin:{appname}_{modelname}_delete", args=(model.pk, ))
    return format_html('<a class="deletelink" href="{}">{}</a>', url, _('delete'))


def email_decorator(email: Optional[str]):
    if not email:
        return "-"
    return format_html('<a href="mailto:{}">{}</a>', email, email[:75])


def icon_yes_no(yes: Any):
    return format_html(
        '<span class="icon-{}"></span>',
        "yes" if yes else "no",
    )
