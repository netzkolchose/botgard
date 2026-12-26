import traceback
from gettext import translation
from typing import Optional, Type, Tuple

import django.core.exceptions
from django.shortcuts import render
from django.http import JsonResponse, HttpRequest, HttpResponse
from django.apps import apps
from django.core.exceptions import FieldError, ValidationError
from django.db import OperationalError, ProgrammingError, InternalError, transaction
from django.db.models import Func
from django.db import models

from config_app.models import CustomProperty
from tools.permissions import login_required
from tools.search_fields import make_filter_term_compatible_with_natural_sort


@login_required
def model_fieldvalues_json(request):
    """
    Return JsonResponse with list of values of model fields based on 'id' and 'term' GET variables.
    - 'id' must be: appname-modelname-fieldname
    - 'term' is any string and results are
        1. items that start with term
        2. items that contain the term
    - 'limit' is an optional string in the form: appname-modelname-fieldname (or field expansion)
        This will limit the results to the ones which are referenced by the limit-model.
        For example:
            id="species-family-family", limit="individuals-individual-species__family_id"
            restricts the returned families to the ones referenced by Individual.species.family
    """
    max_unique_items = 10
    max_items = 1000  # num items to read from db in case of duplicates within the first `max_unique_items`

    def _order_qset(qset, order_field):
        """On PostgreSQL use "C" collation instead of default unicode collation for ordering"""
        try:
            # open new transaction, in case the ordering fails, which invalidates the whole transaction
            with transaction.atomic():
                orderer = Func(order_field, template='(%(expressions)s) COLLATE "C"')
                ordset = qset.order_by(orderer)
                # force eval
                dummy = ordset.first()
                return ordset
        except (OperationalError, ProgrammingError):
            return qset.order_by(order_field)

    def _filter(
            Model: Type[models.Model],
            filters,
            order_field: str,
            limit: Optional[Tuple[Type[models.Model], str]] = None,
    ):
        try:
            with transaction.atomic():
                try:
                    entries = Model.objects.filter(**filters[0]).distinct()
                    for i in filters[1:]:
                        entries = entries.filter(**i).distinct()

                    if limit:
                        entries = entries.filter(
                            pk__in=limit[0].objects.values_list(limit[1], flat=True).distinct()
                        ).distinct()

                except ValidationError:
                    return None

                if not entries.exists():
                    return []
                entries = _order_qset(entries, order_field)
                # force eval
                dummy = entries.first()
                return entries
        except (FieldError, InternalError) as e:
            return None

    def _get_filters(fieldname, terms, filter_mode):
        """construct list of db queries"""
        filters = []
        if filter_mode == "startswith":
            sqlish = "istartswith"
        elif filter_mode == "contains":
            sqlish = "icontains"
        else:#if filter_mode == "exact":
            return [{"%s__exact" % fieldname: terms}]
        for t in terms.split():
            filters.append({"%s__%s" % (fieldname, sqlish): t.strip()})
            sqlish = "icontains"
        return filters

    def _get_entries(
            Model: Type[models.Model],
            fieldname, terms, filter_mode: str,
            limit: Optional[Tuple[Type[models.Model], str]] = None,
            custom_prop: Optional[CustomProperty] = None
    ):
        # find entries that start with first term
        filters = _get_filters(fieldname, terms, filter_mode)
        if custom_prop:
            filters.append({"property": custom_prop})
        entries = _filter(Model, filters, fieldname, limit=limit)
        if entries is None:
            if filter_mode == "startswith":
                return None
            # find entries that contain terms
            filters = _get_filters(fieldname, terms, False)
            entries = _filter(Model, filters, fieldname)
            if entries is None:
                return None
        #print(Model, fieldname, filters)

        short = [("%s" % getattr(x, fieldname)).strip() for x in entries[:max_unique_items]]

        # when duplicates, filter unique values from larger set
        if len(set(short)) < len(short):
            short = []
            shortset = set()
            for e in [("%s" % getattr(x, fieldname)).strip() for x in entries[:max_items]]:
                if e not in shortset:
                    short.append(e)
                    shortset.add(e)
                    if len(short) >= max_unique_items:
                        break
        return short

    def _get_list(request: HttpRequest):
        custom_prop: Optional[CustomProperty] = None
        if (request.GET.get("id") or "").startswith("custom_property_"):
            app, modelname, fieldname = "config_app", "propertyvaluetext", "value"
            try:
                custom_prop = CustomProperty.objects.get(pk=request.GET["id"][16:])
            except CustomProperty.DoesNotExist:
                pass
        else:
            app, modelname, fieldname = request.GET.get("id").split("-")

        limit = request.GET.get("limit")
        if limit:
            limit = limit.split("-")
            limit = (apps.get_model(*limit[:2]), limit[2])

        terms = request.GET.get("term")

        if not terms:
            return JsonResponse({"state": "none", "items": []})

        Model = get_model_for_request(request, app, modelname, fieldname)
        if Model is None:
            return JsonResponse({"state": "none", "items": []})


        if field_permissions := getattr(Model, "field_permissions", None):
            if perm := field_permissions.get(fieldname):
                if not request.user.has_perms([perm]):
                    return JsonResponse({"state": "none", "items": []})

        try:
            field = Model._meta.get_field(fieldname)
        except django.core.exceptions.FieldDoesNotExist:
            return JsonResponse({"state": "none", "items": []})

        if getattr(field, "db_collation", None) == "natural_sort":
            # fix postgres' UPPER conversion from "ß" to "SS"
            terms = make_filter_term_compatible_with_natural_sort(terms)

        ret_state = None

        entries = _get_entries(Model, fieldname, terms, "exact", limit=limit, custom_prop=custom_prop)
        if entries and len(entries) == 1:
            ret_state = "one"

        if not entries:
            entries = _get_entries(Model, fieldname, terms, "startswith", limit=limit, custom_prop=custom_prop)

        if not entries or len(entries) < max_unique_items:
            entries2 = _get_entries(Model, fieldname, terms, "contains", limit=limit, custom_prop=custom_prop)
            if entries2 is not None:
                eset = set(entries or [])
                for e in entries2:
                    if e not in eset and len(entries) < max_unique_items:
                        entries.append(e)

        if not entries:
            entries = []

        if ret_state is None:
            ret_state = "many" if len(entries) > 1 else "one" if len(entries) == 1 else "none"

        ret = {
            "state": ret_state,
            "items": entries,
        }
        if len(entries) == 1:
            filters = {fieldname+"__icontains": terms}
            try:
                ret["fk"] = Model.objects.filter(**filters)[0].pk
            except IndexError:
                ret = {"state": "none"}
        # print(ret)
        return JsonResponse(ret)

    try:
        return _get_list(request)
    except:
        traceback.print_exc()
        return JsonResponse({"error": "bad request"}, status=400)


@login_required
def choice_fieldvalues_json(request):
    max_unique_items = 10

    app, modelname, fieldname = request.GET.get("id").split("-")
    term = request.GET.get("term", "").lower()
    Model = get_model_for_request(request, app, modelname, fieldname)

    if not term:
        return JsonResponse({"state": "empty"})

    field = Model._meta.get_field(fieldname)
    choices = [(c[1].lower(), c[1]) for c in field.choices]
    items = []

    if term:
        for c in choices:
            if c[0].startswith(term):
                items.append(c[1])
                if len(items) >= max_unique_items:
                    break
        items = sorted(items)

        if len(items) < max_unique_items:
            moreitems = []
            for c in choices:
                if term in c[0] and c[1] not in items:
                    moreitems.append(c[1])
                    if len(items) + len(moreitems) >= max_unique_items:
                        break
            items += sorted(moreitems)

    ret = {
        "state": "many" if len(items) > 1 else "one" if len(items) == 1 else "none",
        "items": items,
    }

    return JsonResponse(ret)


def get_model_for_request(request: HttpRequest, app: str, modelname: str, fieldname: str):
    """
    Return the model class for the requested autocomplete id.
    Return None if model is not available (protected)
    """
    if app in (
            # django's
            "sessions", "contenttype", "admin",
            # third-party
            "easy_thumbnails",
            # own apps excluded from autocomplete
            "sidebar", "BotGard", "config_tables", "config_app",
    ):
        return

    if app == "auth":
        if modelname != "user":
            return
        if fieldname not in ("username", "first_name", "last_name", "email"):
            return

    model_cls = apps.get_model(app, modelname)

    return model_cls
