from django.db import models


class ExternalIdField(models.PositiveIntegerField):
    """Primary key of a row that lives in another service.

    Callers may pass a model instance. Only its primary key is stored,
    so this service does not share the other service's tables.
    """

    def get_prep_value(self, value):
        if hasattr(value, "pk"):
            value = value.pk
        return super().get_prep_value(value)

    def pre_save(self, model_instance, add):
        value = getattr(model_instance, self.attname)
        if hasattr(value, "pk"):
            value = value.pk
            setattr(model_instance, self.attname, value)
        return super().pre_save(model_instance, add)
