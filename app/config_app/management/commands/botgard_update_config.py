from django.core.management.base import BaseCommand, CommandError
from django.utils import translation
from django.conf import settings
from django.db import transaction
from django.contrib.gis.geos import Point


class Command(BaseCommand):
    help = 'Create Key-Value pairs in DB for all registered defaults. Does NOT overwrite existing settings!'

    def add_arguments(self, parser):
        parser.add_argument('-f', nargs="+",
                            help=
"""Force update of all (or specified values) in the DB. 
 -f all: will copy all default values over the values in the database.
 -f with a list of keys will only copy the default values for the given keys.""")

    def handle(self, *args, **options):
        update_config_in_database(**options)


def update_config_in_database(verbosity: int = 1, **options):
    from config_app import _defaults
    from config_app.models import KeyValue

    force_update = set()
    if options.get("f"):
        force_update = set(options.get("f"))
        if force_update == {"all"}:
            force_update = set(_defaults.keys())
        else:
            for f in force_update:
                if f not in _defaults:
                    print("Unknown key '%s' in -f option" % f)
                    exit(1)

    missed_updates = []

    with transaction.atomic():
        for key in _defaults:
            value, descr, validator, translateable = _defaults[key]
            is_json = isinstance(value, (list, tuple, dict, bool, int))
            is_geo = isinstance(value, Point)

            qset = KeyValue.objects.filter(key=key)
            if qset.exists():
                kv = qset[0]
                if is_json:
                    if kv.type != "j":
                        print("WARNING: '%s' has a json default-value but database has type '%s'" % (key, kv.type))
                    elif kv.value_json != value:
                        if key not in force_update:
                            print("INFO: '%s': database json value is different but will not be updated" % key)
                            missed_updates.append(key)
                elif is_geo:
                    if kv.type != "g":
                        print("WARNING: '%s' has a geo-point default-value but database has type '%s'" % (key, kv.type))
                    if kv.value_geo != value:
                        if key not in force_update:
                            print("INFO: '%s': database value is different but will not be updated" % key)
                            missed_updates.append(key)
                else:
                    if kv.type not in ("t", "n"):
                        print("WARNING: '%s' has a text default-value but database has type '%s'" % (key, kv.type))
                    if kv.value != value:
                        if key not in force_update:
                            print("INFO: '%s': database value is different but will not be updated" % key)
                            missed_updates.append(key)

                if key in force_update:
                    print("INFO: '%s': overwriting database value from defaults" % key)
                    kv.type = "j" if is_json else ("t" if translateable else "n")
                    if is_json:
                        kv.value_json = value
                    elif not translateable:
                        kv.value_normal_text = value
                    else:
                        kv.value = value
                        # get each translated language
                        for lang, lang_name in settings.LANGUAGES:
                            with translation.override(lang):
                                setattr(kv, "value_%s" % lang, value)
                    kv.save()

            # create new
            else:

                kwargs = dict(key=key)
                if is_json:
                    kwargs["value_json"] = value
                    kwargs["type"] = "j"
                elif is_geo:
                    kwargs["value_geo"] = value
                    kwargs["type"] = "g"
                elif not translateable:
                    kwargs["value_normal_text"] = value
                    kwargs["type"] = "n"
                else:
                    kwargs["value"] = value
                    # get each translated language
                    for lang, lang_name in settings.LANGUAGES:
                        with translation.override(lang):
                            kwargs["value_%s" % lang] = value

                KeyValue.objects.create(**kwargs)
                if verbosity > 1:
                    print("INFO: '%s': created database value" % key)

    if missed_updates and verbosity > 1:
        print()
        print("INFO: The database contains configruation values which are different to the default settings.")
        print("If you want to overwrite the database changes call:")
        print("./manage.py %s -f %s" % (
            __name__.split(".")[-1],
            " ".join(sorted(missed_updates)),
        ))

