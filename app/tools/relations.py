from typing import Type, Optional, Union

from django.db import models
import django.core.exceptions


def get_model_field(
        cls: Union[models.Model, Type[models.Model]],
        field_name: str,
) -> Optional[models.Field]:
    """
    Resolves to field or related fields
    :param cls: Model class or instance
    :param field_name: str, like "field", "related__field" or "related__related__field", ...
    :return:
    """
    tup = field_name.split("__")
    if len(tup) < 2:
        model = cls
    else:
        *relations, foreign_field_name = tup
        model = cls
        for name in relations:
            try:
                model = model._meta.get_field(name).related_model
            except django.core.exceptions.FieldDoesNotExist:
                return None

    try:
        return model._meta.get_field(tup[-1])
    except django.core.exceptions.FieldDoesNotExist:
        return None

