import types
from typing import List, Tuple, Union, Dict, Callable, Iterable, Generator, Optional

from django.db import models
from django.contrib import admin
from django.urls import re_path
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect
from django.http import QueryDict, HttpRequest
from django.utils.text import capfirst
from django.utils.encoding import force_str
from django.utils.translation import gettext as _
from django.http import HttpResponse
from django.urls import reverse
from django.conf import settings
import django.core.exceptions
from django.contrib.admin.utils import label_for_field
from django.contrib.auth import get_user_model

from tools.fieldsets import remove_from_fieldsets, iterate_fields_from_fieldset
from .forms import TableSettingsForm
from .models import TableSettings
from .changelist import ConfigurableChangeList
from tools.csv_response import csv_response, xlsx_response
from config_app.models import CUSTOM_PROPERTY_TYPE_CHOICES, CustomProperty, CUSTOM_PROPERTY_MODEL_TYPES
from BotGard.basemodel import botgard_base_model_patch_fieldsets, CREATION_FIELDS
import config_app


User = get_user_model()


config_app.register_key(
    "sticky_table_headers",
    {"sticky": False, "height": "75vh"},
    description="""Make table headers stick to the top, so they are always visible when scrolling.
<br/>The attribute '<b>sticky</b>' must be set to 'true' to activate sticky headers.
<br/>The attribute '<b>height</b>' defines the height of the table container (in CSS).""",
)


class Configurable(object):
    """
    Base class for registering configurable methods.
    The class to function mapping is done upon instantiation of a derived class.
    Therefore it is needed to have at least one instance of a type before a
    type specific lookup is made.
    """
    _registered_funcs = set()
    _cls2func = {}

    def __new__(cls, *args, **kwargs):
        if cls not in cls._cls2func:
            attrs = cls.__dict__.values()
            cls._cls2func.setdefault(cls, set())
            for func in cls._registered_funcs:
                if func in attrs:
                    cls._cls2func[cls].add(func)
        return object.__new__(cls)

    @classmethod
    def get_configurable_funcs(cls, classtype):
        return cls._cls2func.get(classtype, set())

    @classmethod
    def register(cls, f):
        cls._registered_funcs.add(f)
        return f

    def apply_blacklist(self, names):
        """Applies 'blacklist' from ModelAdmin class"""
        blacklist = self.blacklist if hasattr(self, "blacklist") else ("id",)
        try:
            ret = []
            for n in names:
                name = n[1] if isinstance(n, tuple) and len(n) == 4 else n
                if name not in blacklist:
                    ret.append(n)
            if not ret:
                raise RuntimeError("apply_blacklist in Configurable returned EMPTY list")
            return ret
        except AttributeError:
            pass
        return names


configurable = Configurable.register

class ForeignKeyFilter(admin.AllValuesFieldListFilter):
    """
    Class to enable filter-queries of the form ?foreignkeyfield__field__icontains.
    It's not meant for the filter-box but to allow a certain foreign field to be filtered
    in the changelist table headers.
    """
    def __init__(self, field, request, params, model, model_admin, field_path):
        super(ForeignKeyFilter, self).__init__(
            field, request, params, model, model_admin, field_path,
        )

    def expected_parameters(self):
        return [self.lookup_kwarg, self.lookup_kwarg_isnull]

    def lookups(self):
        return (('', ''), )

    def choices(self, changelist):
        yield {}

    def has_output(self):
        return False


class CustomHeaderFilter:
    """
    Abstract base for implementing custom filters in table headers.

    Use like:
    ```
    class MyModel(models.Model):
        ...
        @configurable
        def some_decorator(self):
            return self.value
        some_decorator.short_description = _("something")
        some_decorator.custom_header_filter = MyCustomHeaderFilter()

    ```
    """

    def render_widget(self, request: HttpRequest) -> str:
        """
        This method must return the markup for the widget in the table header.

        Check ConfigurableTable.header_search_widget() for implementation details
        """
        raise NotImplementedError


class CustomSelectHeaderFilter(CustomHeaderFilter):

    def __init__(
            self,
            query_name: str,
            choices: List[Tuple[str, str]],
    ):
        """
        Custom header filter as choice box
        :param query_name: str, name of the filter query, eg url?<query_name>=<choice>
        :param choices: list of tuple[str, str], empty choice with "" value is rendered automatically
        """
        self.query_name = query_name
        self.choices = choices

    def render_widget(self, request: HttpRequest):
        value = request.GET.get(self.query_name) or ""
        return ConfigurableTable._get_search_widget_choice_box(
            {
                "query": self.query_name,
                "value": value,
                "inactive": "" if value else "inactive",
            },
            self.choices,
        )


class CustomPropertyHeaderFilter(CustomHeaderFilter):

    def __init__(
            self,
            property: CustomProperty,
    ):
        self.property = property
        self.query_name = f"custom_property_{self.property.pk}"

    def render_widget(self, request: HttpRequest):
        value = request.GET.get(self.query_name) or ""
        context = {
            "query": self.query_name,
            "value": value,
            "inactive": "" if value else "inactive",
        }
        if self.property.type == "bool":
            return ConfigurableTable._get_search_widget_boolean(context)
        elif self.property.type in ("text", "text_long"):
            if choices := self.property.get_choices():
                return ConfigurableTable._get_search_widget_choice_box(
                    context,
                    choices=[(c, c) for c in choices],
                )
            else:
                context.update({
                    "data-ac-json-url": reverse("ajax:model_json"),
                    "data-ac-id": f"custom_property_{self.property.pk}",
                })
                return ConfigurableTable._get_search_widget_text(context)
        elif self.property.type == "user":
            return ConfigurableTable._get_search_widget_choice_box(
                context,
                choices=[
                    (u, u) for u in User.objects.all().order_by("username").values_list("username", flat=True)
                ],
            )

        raise NotImplementedError(f"CustomProperty.type '{self.property.type}'")


class ConfigurableTable(admin.ModelAdmin, Configurable):
    change_list_template = 'config_tables/change_list.html'
    configuretable_template = 'config_tables/configuretable.html'
    save_on_top = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._custom_properties: Union[None, List[CustomProperty]] = None
        self._custom_property_decorators: Dict[str, Callable] = {}

    @property
    def custom_properties(self) -> List[CustomProperty]:
        if self._custom_properties is None:
            self._custom_properties = list(CustomProperty.objects.filter(
                model=CustomProperty.get_model_label(self.model)
            ).order_by("order", "name"))
        return self._custom_properties

    def __getattr__(self, key):
        if not (isinstance(key, str) and key.startswith("custom_property_decorator_")):
            return super().__getattribute__(key)

        # dynamically create a decorator method that displays the custom property for use in changelist
        if key not in self._custom_property_decorators:
            try:
                prop = CustomProperty.objects.get(
                    pk=key[26:],  # slice the "custom_property_decorator_" part away
                    model=CustomProperty.get_model_label(self.model),
                )
            except CustomProperty.DoesNotExist:
                raise AttributeError(f"No property: {key}")

            def _func(instance):
                return prop.get_decorator_value_for_model(instance)
            _func.__name__ = f"custom_property_decorator_{prop.pk}"
            _func.short_description = prop.name
            # TODO: this might duplicate the rows :-(
            # _func.admin_order_field = f"custom_values_{prop.type.split('_')[0]}__value"
            _func.custom_header_filter = CustomPropertyHeaderFilter(property=prop)
            self._custom_property_decorators[key] = _func
        return self._custom_property_decorators[key]

    def _get_actual_tablesettings_object(self, request) -> TableSettings:
        user = request.user
        modelstring = '%s.%s' % (self.model._meta.app_label, self.model._meta.model_name)
        try:
            tablesettings = TableSettings.objects.get(user=user, model=modelstring)
        except TableSettings.DoesNotExist:
            tablesettings = TableSettings(
                user=user,
                model=modelstring,
                settings=super().get_list_display(request),
            )

        tablesettings.settings = self._filter_fields(request, tablesettings.settings)
        return tablesettings

    def _filter_fields(
            self,
            request,
            columns: Union[Iterable[str], Iterable[Tuple]],
            by_blacklist: bool = True,
    ) -> Union[Tuple[str], Tuple[Tuple]]:
        """
        Filters fieldnames (or column attributes in tree-view) by
            - blacklist
            - existing fields
            - field-level (or decorator-level) permissions

        Set `by_blacklist` to False if filtering changeform fields
        """
        _user_permissions = None
        _blacklist = (
            set(getattr(self, "blacklist", None) or ())
            | set(getattr(self.model, "blacklist", None) or ())
        ) if by_blacklist else ()
        model_field_permissions = getattr(self.model, "field_permissions", None) or {}

        def _include_field(name: str) -> bool:
            nonlocal _user_permissions

            # remove by blacklist, even if previously has been added to table-configuration
            if name in _blacklist:
                return False
            field = getattr(self.model, name, None) or getattr(self, name, None)

            # fix old table-configurations that require fields that are gone
            if not field:
                return False

            # remove fields with unfulfilled permissions
            if perm := model_field_permissions.get(name):
                if _user_permissions is None:
                    _user_permissions = set(request.user.get_all_permissions())
                if perm not in _user_permissions:
                    return False

            # remove decorators with unfulfilled permission
            if perm := getattr(field, "permission", None):
                if _user_permissions is None:
                    _user_permissions = set(request.user.get_all_permissions())
                if perm not in _user_permissions:
                    return False

            return True

        ret_columns = []

        for col in columns:
            if isinstance(col, str) and not _include_field(col):
                continue
            if isinstance(col, (tuple, list)) and not _include_field(col[1]):
                continue
            ret_columns.append(col)
        return tuple(ret_columns)

    def get_list_display(self, request) -> Tuple[str]:
        return self._get_actual_tablesettings_object(request).settings

    def get_list_display_csv(self, request):
        l = list(self.get_list_display(request))
        ret = []
        for x in l:
            if hasattr(self.model, x):
                X = getattr(self.model, x)
                if hasattr(X, "exclude_csv") and X.exclude_csv:
                    continue
            ret.append(x)
        return tuple(ret)

    def get_list_filter(self, request):
        ret_list = super().get_list_filter(request)
        ret_list = list(ret_list)
        # add custom properties to list filters
        for prop in CustomProperty.get_properties_for_model(self.model):
            ret_list.append(prop.create_list_filter())
        return ret_list

    def get_urls(self):
        urls = super(ConfigurableTable, self).get_urls()
        admin_site = self.admin_site
        opts = self.model._meta
        info = opts.app_label, opts.model_name
        configtable_urls = [
            re_path(r"^configuretable/$", admin_site.admin_view(self.configuretable_view), name='%s_%s_configuretable' % info),
            re_path(r"^configuretable/tree/$", admin_site.admin_view(self.tree_view), name='%s_%s_configuretable_tree' % info),
            re_path(r"^(?P<format>(csv|xlsx))/$", admin_site.admin_view(self.csv_view), name='%s_%s_csv' % info),
            re_path(r"^print/$", admin_site.admin_view(self.print_view), name='%s_%s_print' % info),
        ]
        return configtable_urls + urls

    def _get_verbose_name(self, attr_name):
        def _verbose_it(el):
            if isinstance(el, types.MethodType):
                return getattr(el, 'short_description', getattr(el, '__name__', 'error'))
            return el.verbose_name

        obj = self
        s = ''
        if attr_name.startswith('__'):
            return attr_name
        for el in attr_name.split('__'):
            #print( 'run', el, s )
            try:
                tmp = getattr(obj, el)
            except AttributeError:
                try:
                    tmp = getattr(obj.model, el)
                except AttributeError:
                    tmp = obj.model._meta.get_field(el)
            s += _verbose_it(tmp)
            #s += label_for_field(tmp, )
            s += ' --> '
            obj = tmp
        return s.strip(' --> ')

    def get_fieldsets(self, request, obj=None):
        """
        Patches the fieldsets to
            - include custom-properties and creation fields
            - remove fields by field-level permissions
        """
        fieldsets = super().get_fieldsets(request, obj)

        # add custom-props and creation-fields
        fieldsets = botgard_base_model_patch_fieldsets(self.model, fieldsets)

        # remove by field-level permissions
        all_fields = list(iterate_fields_from_fieldset(fieldsets))
        filtered_fields = self._filter_fields(request, all_fields, by_blacklist=False)
        remove_fields = set(all_fields) - set(filtered_fields)
        if remove_fields:
            fieldsets = remove_from_fieldsets(fieldsets, *remove_fields)

        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if getattr(self.model, "_has_creation_fields", None):
            fields = list(fields)
            for field in CREATION_FIELDS:
                if field not in fields:
                    fields.append(field)
        return tuple(fields)

    def configuretable_view(self, request, extra_context=None):
        if not (
            self.has_view_or_change_permission(request) or self.has_add_permission(request)
        ):
            raise PermissionDenied

        # POST (save)
        if request.method == 'POST':
            return_url = 'admin:%s_%s_changelist' % (self.model._meta.app_label,
                                                     self.model._meta.model_name)
            tablesettings = self._get_actual_tablesettings_object(request)
            if "_delete" in request.POST:
                try:
                    tablesettings.delete()
                except (AssertionError, ValueError):  # in case, there is no settings yet
                    pass
                return redirect(return_url)
            POST = request.POST.copy()
            POST['user'] = tablesettings.user.pk
            POST['model'] = tablesettings.model
            form = TableSettingsForm(data=POST, instance=tablesettings, extra_opts=self.model._meta)
            if form.is_valid():
                form.save().save()
                return redirect(return_url)
            else:

                # translate / prettyprint selected elements
                selected = []
                for elem in tablesettings.settings:
                    selected.append((elem, label_for_field(elem, self.model, self)))

                form.reset_selection(selected)
                model = self.model
                opts = model._meta
                try:
                    each_context = self.admin_site.each_context(request)
                except TypeError:  # Django <= 1.7 pragma: no cover
                    each_context = self.admin_site.each_context()

                context = dict(
                    each_context,
                    opts=opts,
                    app_label=opts.app_label,
                    module_name=capfirst(opts.verbose_name),
                    title=_("Configure table %(name)s") % {"name": force_str(opts.verbose_name_plural)},
                    form=form,
                    media=form.media
                )
                context.update(extra_context or {})
                return render(request, self.configuretable_template, context)

        # GET
        model = self.model
        opts = model._meta
        try:
            each_context = self.admin_site.each_context(request)
        except TypeError:  # Django <= 1.7 pragma: no cover
            each_context = self.admin_site.each_context()

        # get actual table settings for this model
        tablesettings = self._get_actual_tablesettings_object(request)

        # translate / prettyprint selected elements
        selected = []
        for elem in tablesettings.settings:
            # fix old configurations that require fields that are gone
            if hasattr(self.model, elem) or hasattr(self, elem):
                selected.append((elem, label_for_field(elem, self.model, self)))

        form = TableSettingsForm(instance=tablesettings, selected=selected, extra_opts=opts)

        context = dict(
            each_context,
            opts=opts,
            app_label=opts.app_label,
            module_name=capfirst(opts.verbose_name),
            title=_("Configure table %(name)s") % {"name": force_str(opts.verbose_name_plural)},
            form=form,
            media=form.media,
        )
        context.update(extra_context or {})
        return render(request, self.configuretable_template, context)

    def get_modelattributes_treepart(self, model, path='', settings=None):
        """
        Get model attributes as a treepart.
        """
        settings = settings or []
        return [(attr.verbose_name,
                 path + '__' + attr.name if path else attr.name,
                 None if not isinstance(attr, models.ForeignKey) else attr.related_model,
                 True if attr.name in settings else False)
                for attr in model._meta.fields]

    def get_decorated_functions(self, model, path='', settings=None):
        """
        Get all decorated function for a treepart.
        Note: This can only get decorator function defined at model level for sub treeparts
        since we have no knowledge about any model associated ModelAdmin class definition.
        """
        # create a dummy model instance to trigger correct function association
        model()

        settings = settings or []

        # fetch decorator functions from model
        funcs = self.get_configurable_funcs(model).copy()

        # if we are at base admin level fetch also ModelAdmin decorator function
        if model == self.model:
            funcs |= self.get_configurable_funcs(self.__class__)
            for prop in CustomProperty.get_properties_for_model(self.model):
                if f := getattr(self, f"custom_property_decorator_{prop.pk}", None):
                    funcs.add(f)

        return [
            (
                str(getattr(f, 'short_description', getattr(f, '__name__', 'error'))),
                f.__name__,
                None,
                True if f.__name__ in settings else False
            )
            for f in funcs
        ]

    def tree_view(self, request, extra_context=None):
        """
        Render a treepart of configurable attributes.
        """
        if not (
            self.has_view_or_change_permission(request) or self.has_add_permission(request)
        ):
            raise PermissionDenied

        path = request.GET.get('ttt')
        path = path or ''
        model = self.model

        # commented since not used atm
        #if path:
        #    attr = self.model
        #    for el in path.split('__'):
        #        try:
        #            attr = attr._meta.get_field(el).rel.to
        #        except AttributeError:
        #            break
        #    model = attr

        # generate attributes list from
        # 1) database fields (or POST if in save cycle)
        # 2) decorator functions
        # 3) back relations
        settings = self.get_list_display(request)
        attributes = self.get_modelattributes_treepart(model, path, settings)
        attributes += self.get_decorated_functions(model, path, settings)

        attributes = self._filter_fields(request, attributes)

        # alphabetic sorting
        attributes = sorted(attributes, key=lambda a: a[0].lower())

        ctx = {'attributes': attributes}
        return render(request, 'config_tables/treepart.html', ctx)

    def header_search_widget(self, request, field_name: str, dic: dict):
        """
        Returns html-markup to be inserted into the table of django.admin's change_list_result.html
        Uses request to pre-populate the input.
        Supports model fields, foreign fields and decorators
        :param request: The web request for the change_list view, containing all current GET queries
        :param field_name: The name of the model field or decorator
        :param dic: temporary dict used to identify multiple widgets to the same model-field
                    which causes trouble.
        :return: a html string, or None if field is not filterable
        """

        accepted_fields = (models.CharField, models.TextField,
                           models.ForeignKey,
                           models.IntegerField, models.BigIntegerField, models.DecimalField,
                           models.PositiveIntegerField, models.PositiveSmallIntegerField,
                           models.SmallIntegerField, models.FloatField,
                           models.DateField, models.DateTimeField, models.TimeField,
                           models.EmailField, models.IPAddressField, models.GenericIPAddressField,
                           models.URLField, models.UUIDField, models.BooleanField, models.NullBooleanField,
                           models.FileField, models.FilePathField,
                           models.ManyToManyField,
                           )

        ac_model = "%s.%s" % (self.model._meta.app_label, self.model._meta.model_name)
        ac_field_name = field_name
        original_field = None

        # see if a model field
        try:
            field = self.model._meta.get_field(field_name)
            if not isinstance(field, accepted_fields):
                return None
            used_field_name = field_name
            original_field = field

        # see if decorator function
        except django.core.exceptions.FieldDoesNotExist:
            if field_name.startswith("custom_property_decorator_"):
                func = getattr(self, field_name, None)
            else:
                func = getattr(self.model, field_name, None)
            if not callable(func):
                return None

            # check for CustomHeaderFilter
            custom_filter = func.__dict__.get("custom_header_filter", None)
            if custom_filter:
                return custom_filter.render_widget(request)

            # get actual field-name from decorator
            used_field_name = func.__dict__.get("searchable_field", None)
            if not used_field_name:
                used_field_name = func.__dict__.get("admin_order_field", None)
            if not used_field_name:
                return None
            ac_field_name = used_field_name

            # try to get original model's field from decorator function
            if original_field_name := func.__dict__.get("original_field", None):
                try:
                    original_field = self.model._meta.get_field(original_field_name)
                except django.core.exceptions.FieldDoesNotExist:
                    pass

            # try to get field from fieldname
            try:
                field = self.model._meta.get_field(used_field_name)
            except django.core.exceptions.FieldDoesNotExist:
                field = None

            # try foreign field
            if not field:
                tup = used_field_name.split("__")
                # print("tup", tup)
                if len(tup) == 2:  #TODO-3: tup can have len 3 wat now? look below
                    model_name, foreign_field_name = tup

                    try:
                        field = self.model._meta.get_field(model_name)
                    except django.core.exceptions.FieldDoesNotExist:
                        field = None
                    if field and hasattr(field, "related_model") and field.related_model:
                        try:
                            # TODO-3: rel is deprecated, field.related_model._meta instead, look below to next todo
                            meta = field.related_model._meta
                            field = meta.get_field(foreign_field_name)
                        except django.core.exceptions.FieldDoesNotExist:
                            # that would only be a link to foreign decorator!?
                            field = None

            if field and not isinstance(field, accepted_fields):
                return None

        is_choices = isinstance(field, models.CharField) and field.choices
        is_boolean = isinstance(field, models.BooleanField)
        is_date = isinstance(field, (models.DateField, models.DateTimeField))

        # sql-ish query string for this model field
        query_string = "icontains" if not (is_choices or is_boolean) else "exact"

        # add foreign key redirection to query string
        foreign_field_name = None  # the name of the field in related model
        if isinstance(field, models.ForeignKey):
            for i in self.list_filter:
                try:
                    len(i)
                except TypeError:
                    continue
                # try to get name from installed ForeignKeyFilter
                if len(i) == 2:
                    tup = i[0].split("__")

                    # TODO-3: if not len(tup) == 2: breaks views in case species__family__family...
                    if not len(tup) >= 2:
                        continue
                    if tup[0] == field_name:
                        foreign_field_name = tup[1]
                        break
            if not foreign_field_name:
                return None
            query_string = "%s__%s" % (foreign_field_name, query_string)

            field = field.related_model._meta.get_field(foreign_field_name)

        # markup replacement-strings
        context = {
            "query": "%s__%s" % (used_field_name, query_string),
            "alt": _("Remove filter for %s") % field_name,
        }

        # prepopulate value of input field
        input_value = ""
        for j in request.GET.keys():
            if context.get("query") == j:
                input_value = request.GET.get(j, "")
                break

        context.update({
            "value": input_value,
            "inactive": "" if input_value else "inactive",
        })

        # enrichment for autocomplete
        if field:
            ac_model = "%s.%s" % (field.model._meta.app_label, field.model._meta.model_name)
            ac_field_name = field.name
        context.update({
            "data-ac-json-url": reverse("ajax:model_json"),
            "data-ac-id": ("%s.%s" % (ac_model, ac_field_name)).replace(".", "-")
        })
        # for related fields, limit autocomplete to actually used instances
        #   e.g. when searching through species__family__genus in individual changelist
        #   then limit search to Individual.species__family instances
        if not field or field.model != self.model:
            limit_field_name = None
            if "__" in used_field_name:
                limit_field_name = "__".join(used_field_name.split("__")[:-1])
            elif field and foreign_field_name:
                limit_field_name = used_field_name
            if original_field and isinstance(original_field, models.ManyToManyField):
                # limit by checking many2many related PKs
                limit_field_name = f"{original_field.name}__pk"
            else:
                # limit by simple foreignkey related PKs
                limit_field_name = f"{limit_field_name}_id"
            if limit_field_name:
                context["data-ac-limit"] = "{}-{}-{}".format(
                    self.model._meta.app_label,
                    self.model._meta.model_name,
                    limit_field_name,
                )

        # avoid if there already is a widget with this query
        if context.get("query") in dic:
            return None
        dic.setdefault(context.get("query"), True)

        if is_choices:
            return self._get_search_widget_choice_box(context, field.choices)
        elif is_boolean:
            return self._get_search_widget_boolean(context)
        else:
            return self._get_search_widget_text(context)

    @classmethod
    def _get_search_widget_boolean(cls, context):
        return cls._get_search_widget_choice_box(context,
                                                  (('1', _('yes')),
                                                   ('0', _('no'))))

    @classmethod
    def _get_search_widget_text(cls, context):
        ctx = context.copy()
        ctx.update({"id": 'id="%s"' % context["id"] if context.get("id", None) else ""})
        datatags = []
        for key in context:
            if key.startswith("data"):
                datatags.append('%s="%s"' % (key, context[key]))
        ctx["datatags"] = " ".join(datatags)
        return """
        <div class="filter-form-wrapper">
            <input %(id)s name="%(query)s" class='filter-form-element autocomplete-modelfield' value='%(value)s' %(datatags)s>
            <button class="filter-form-reset %(inactive)s"></button>
        </div>
        """ % ctx

    @classmethod
    def _get_search_widget_choice_box(cls, context, choices):
        html = ""
        for choice in choices:
            html += '<option value="%s" %s>%s</option>' % (
                choice[0],
                'selected="selected"' if context.get("value", "") == choice[0] else '',
                choice[1],
            )
        context.setdefault("choices", html)
        return """
        <div class="filter-form-wrapper">
            <select name="%(query)s" class="filter-form-element">
                <option value="">-</option>
                %(choices)s
            </select>
        </div>
        """ % context

    def header_search_widgets(self, request):
        """
        Returns a list of html-strings to be inserted into the table of django.admin's change_list_result.html
        :param request: The web request for the change_list view, containing all current GET queries
        :return: list of strings, one per model column
        """
        actions = self.get_actions(request)
        widgets = []

        if "_popup" not in request.GET and actions:
            widgets.append("<!-- empty action check field -->")
        dic = {}

        for field_name in self.get_list_display(request):
            html = self.header_search_widget(request, field_name, dic)
            widgets.append(html if html else "-")
        return widgets

    def _prepare_queries_for_subview(self, qd, ofs=-1):
        """Changes the sort columns in the QueryDict because
        we do not show the first action column.
        :return: new QueryDict"""
        import math
        ret = QueryDict(mutable=True, encoding=qd.encoding)
        for k in qd:
            v = qd[k]
            if k == "o" and qd[k]:
                v = ".".join([str(int(math.copysign(abs(int(x))+ofs, int(x)))) for x in v.split(".")])
            ret.setdefault(k, v)
        ret.setdefault("all", "1")
        return ret

    def construct_change_message(
        self, request, form, formsets, add = ...
    ):
        """Patch change_message to avoid logging no-updates to custom_values_text|bool"""
        messages = super().construct_change_message(request, form, formsets, add)
        # first of all, remove logs about "values text|bool|user" entirely
        for message in messages:
            if changed := message.get("changed"):
                if fields := changed.get("fields"):
                    changed["fields"] = [f for f in fields if f not in ("text values", "bool values", "user values")]

        # TODO: unfortunately this method is called after the ModelAdmin has saved the model instance
        #   so i'm really not sure how we could detect changes to PropertyValue<Type> instances
        # UPDATE: The comparison is made in AutoCompleteForm.changed_fields
        #for prop in self.custom_properties:
        #    if value := form.data.get(f"custom-property-{prop.pk}"):
        #        if prop.type == "bool":
        #            value = value == "on"

        return messages

    def changelist_view(self, request, extra_context=None, **kwargs):
        """
        Insert header search field markup into render context,
        also add sort/filter queries for csv export
        """
        # get focused element and remove the query param from the request
        focus_input = request.GET.get("_focus_input")
        if focus_input:
            patched_params = request.GET.copy()
            patched_params.pop("_focus_input")
            request.GET = patched_params

        extra_context = extra_context or {}
        cl = self._get_change_list(request)
        num_items_per_sec = 1000000
        if not cl:
            num_items = 0
        else:
            num_items = cl.result_list.count()

            # messure time it takes to render the complete django list
            if num_items > 100:
                from django.contrib.admin.templatetags.admin_list import results
                import time
                starttime = time.time()
                endtime = starttime
                count = 0
                cl.result_list = cl.result_list[:30]
                for htmlrow in results(cl):
                    count += 1
                    endtime = time.time()
                    if endtime - starttime > 0.2:
                        break
                # print(count, endtime-starttime)
                num_items_per_sec = int(count / max(0.0001, endtime - starttime))

        extra_context.update({
            'change_list_searchable_headers': self.header_search_widgets(request),
            'queries_serialized': self._prepare_queries_for_subview(request.GET).urlencode(),
            # for popup changelists, we need to preserve special variables that django needs
            'django_hidden_fields': (
                ("_popup", request.GET.get("_popup")),
                ("_to_field", request.GET.get("_to_field")),
                ("_focus_input", focus_input),
            ),
            'num_list_items': num_items,
            'num_list_items_per_sec': num_items_per_sec,
        })
        res = super(ConfigurableTable, self).changelist_view(request, extra_context=extra_context)
        return res

    def get_changelist(self, request, **kwargs):
        return ConfigurableChangeList

    def _get_change_list(self, request):
        """
        copied from django.contrib.admin.options.ModelAdmin
        used to determine the number of lines in an admin change_list
        """
        from django.contrib.admin.options import IncorrectLookupParameters
        opts = self.model._meta
        app_label = opts.app_label
        if not (self.has_view_or_change_permission(request, None)):
            raise PermissionDenied

        list_display = self.get_list_display(request)
        list_display_links = self.get_list_display_links(request, list_display)
        list_filter = self.get_list_filter(request)
        search_fields = self.get_search_fields(request)
        sortable_by = self.get_sortable_by(request)
        list_select_related = self.get_list_select_related(request)

        ChangeList = self.get_changelist(request)
        try:
            cl = ChangeList(
                request=request,
                model=self.model,
                list_display=list_display,
                list_display_links=list_display_links,
                list_filter=list_filter,
                date_hierarchy=self.date_hierarchy,
                search_fields=search_fields,
                list_select_related=list_select_related,
                list_per_page=10000000,
                list_max_show_all=10000000,
                list_editable=self.list_editable,
                model_admin=self,
                sortable_by=sortable_by,
                search_help_text=None,
            )
            cl.formset = None
            return cl
        except IncorrectLookupParameters:
            return None

    def print_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.update({"_for_print":True})
        return self.csv_view(request, extra_context=extra_context)

    ITER_CHANGELIST_ROWS_PAGE_SIZE = 5000
    def iter_changelist_rows(
            self,
            request: HttpRequest,
            filter_columns: Optional[List[str]] = None,
    ) -> Generator[Dict[str, str], None, None]:
        from django.contrib.admin.templatetags.admin_list import result_headers, results

        list_display = self.get_list_display(request)
        list_display_links = self.get_list_display_links(request, list_display)
        list_filter = self.get_list_filter(request)
        search_fields = self.get_search_fields(request)
        list_select_related = self.get_list_select_related(request)
        sortable_by = self.get_sortable_by(request)

        ChangeList = self.get_changelist(request)

        old_request_params = request.GET
        new_request_params = QueryDict(mutable=True)
        new_request_params.update(request.GET)
        try:
            request.GET = new_request_params
            page_idx = 1
            num_rows_yielded = 0
            num_rows_total = None
            include = None
            while True:
                request.GET["p"] = page_idx

                batch_size = self.ITER_CHANGELIST_ROWS_PAGE_SIZE
                cl = ChangeList(
                    request=request,
                    model=self.model,
                    list_display=list_display,
                    list_display_links=list_display_links,
                    list_filter=list_filter,
                    date_hierarchy=self.date_hierarchy,
                    search_fields=search_fields,
                    list_select_related=list_select_related,
                    list_per_page=batch_size,       # self.list_per_page,
                    list_max_show_all=batch_size,   # self.list_max_show_all,
                    list_editable=[],               # self.list_editable,
                    model_admin=self,
                    sortable_by=sortable_by,
                    search_help_text=None,
                )
                cl.formset = None

                if include is None:
                    if not filter_columns:
                        include = [True] * len(list_display)
                    else:
                        include = [
                            True if x in filter_columns else False
                            for x in list_display
                        ]

                    headers = {
                        list_display[i]: x["text"]
                        for i, x in enumerate(result_headers(cl))
                        if include[i]
                    }
                    yield headers

                for row in results(cl):
                    yield {
                        list_display[i]: v
                        for i, v in enumerate(row)
                        if include[i]
                    }
                    num_rows_yielded += 1

                if num_rows_total is None:
                    num_rows_total = cl.result_count

                if num_rows_yielded >= num_rows_total:
                    break
                else:
                    page_idx += 1

        finally:
            request.GET = old_request_params

    def csv_view(self, request, format: str = "csv", extra_context=None):
        from django.utils.html import escape
        import bs4 as bs

        def unescape(x):
            return x.replace("&nbsp;", " ").replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'").strip()

        if not self.has_change_permission(request, None):
            raise PermissionDenied

        opts = self.model._meta

        for_print = extra_context and "_for_print" in extra_context

        headers = None
        res = []
        for htmlrow in self.iter_changelist_rows(
                request,
                filter_columns=self.get_list_display_csv(request),
        ):
            if headers is None:
                headers = [unescape(x) for x in htmlrow.values()]
            else:
                row = []
                for name, v in htmlrow.items():
                    field = getattr(self.model, name, None) or getattr(self, name, None)
                    if field and hasattr(field, "as_csv"):
                        v = field.as_csv(v)
                    if v.startswith("<"):
                        if "icon-yes" in v:
                            v = "X"
                        elif "icon-no" in v:
                            v = "-"
                        else:
                            soup = bs.BeautifulSoup(v, "html.parser")
                            v = soup.text
                    row.append(unescape(v))
                res.append(row)

        if for_print:
            headers = [
                escape(h).replace(" ", "&nbsp;")
                for h in headers
            ]
            ctx = {
                "headers": headers,
                "rows": res,
                "title": "%s %s" % (len(res), opts.verbose_name_plural),
                "branding": self.admin_site.site_header,
            }
            ctx.update(self.admin_site.each_context(request))
            ctx.update(extra_context or {})
            return render(request, "config_tables/print_change_list.html", ctx)
        else:
            filename = opts.verbose_name_plural
            if format == "csv":
                return csv_response(f"{filename}.csv", headers, res)
            elif format == "xlsx":
                return xlsx_response(f"{filename}.{settings.EXCEL_EXTENSION}", headers, res)
            else:
                raise ValueError(f"Unsupported format '{format}'")

    class Media:
        css = {"screen": (
            'config_tables/searchable_admin_list.css',
            'config_tables/jquery-ui.min.css',
            )
        }
        js = (
            'config_tables/jquery-ui.min.js',
            'config_tables/searchable_admin_list.js',
            'ajax/autocomplete.js',
        )


class TableSettinsAdmin(admin.ModelAdmin):
    #form = TableSettingsForm

    def get_model_perms(self, request):
        """
        Return empty perms dict thus hiding the model from admin index.
        """
        return {}


admin.site.register(TableSettings, TableSettinsAdmin)