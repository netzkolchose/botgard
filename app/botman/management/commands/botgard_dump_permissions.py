from typing import Type, List, Optional

import fnmatch
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import models
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission


class Command(BaseCommand):
    help = 'Dump all permission names, optionally filtered'

    def add_arguments(self, parser):
        parser.add_argument(
            "-f", "--filter", type=str,
            help="Optional filter pattern",
        )

    def handle(self, filter: str, **options):
        dump_permissions(filter)


def dump_permissions(filter: Optional[str] = None):
    qset = Permission.objects.all().order_by("content_type__app_label", "content_type__model", "codename")
    app_label = None
    for p in qset:

        name = f"{p.content_type.model}.{p.codename}"

        if filter and filter not in name:
            continue

        if p.content_type.app_label != app_label:
            print(f"\n-- {p.content_type.app_label} --\n")
            app_label = p.content_type.app_label

        print(name)
