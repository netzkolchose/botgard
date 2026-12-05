from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import models, transaction
from django.contrib.auth import get_user_model
from django.contrib.admin.models import LogEntry
from tqdm import tqdm

from botman.models import *
from species.models import *
from entrybook.models import *
from individuals.models import *
from herbaria.models import *

User = get_user_model()

ALL_MODELS = (
    BotanicGarden,
    Family,
    Species,
    Entry,
    Dispatch,
    Territory,
    Department,
    Individual,
    Herbarium,
    HerbariumSpecimen
)

class Command(BaseCommand):
    help = 'Update the created_date/created_by/modified_date/modfied_by fields from django logs'

    def add_arguments(self, parser):
        pass

    def handle(self, **options):
        migrate_audits()


def migrate_audits(model_classes = ALL_MODELS):
    for Model in model_classes:
        with transaction.atomic():
            content_type = ContentType.objects.get_for_model(Model)

            qset = Model.objects.all().order_by("pk")
            qset = (
                qset.filter(created_date=None)
                | qset.filter(modified_date=None)
            ).values_list("pk", "created_date", "modified_date")

            num_creates = 0
            num_modifies = 0
            with tqdm(qset, desc=Model.__name__, total=qset.count()) as progress:
                for pk, created_date, modified_date in progress:
                    update_values = {}
                    log_qset = LogEntry.objects.filter(
                        content_type=content_type,
                        object_id=pk,
                    )
                    if log_qset.exists():
                        logs = list(log_qset.order_by("action_time"))

                        if not created_date:
                            for l in logs:
                                if l.action_flag == 1:
                                    update_values["created_date"] = l.action_time.date()
                                    update_values["created_by"] = l.user
                                    break

                        if not modified_date:
                            for l in reversed(logs):
                                if l.action_flag == 2:
                                    update_values["modified_date"] = l.action_time.date()
                                    update_values["modified_by"] = l.user
                                    break

                    if update_values:
                        Model.objects.filter(pk=pk).update(**update_values)
                        if "created_date" in update_values:
                            num_creates += 1
                        if "modified_date" in update_values:
                            num_modifies += 1

                        progress.set_postfix({"added creates": num_creates, "added modifies": num_modifies})



