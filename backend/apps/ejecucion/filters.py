import django_filters
from django.db.models import Q

from .models import GastoEjecutado, RegistroEjecucion, RegistroTrabajo


class FiltroRegistroEjecucion(django_filters.FilterSet):
    periodo_inicio__gte = django_filters.DateFilter(field_name="periodo_inicio", lookup_expr="gte")
    periodo_fin__lte = django_filters.DateFilter(field_name="periodo_fin", lookup_expr="lte")
    mis_registros = django_filters.BooleanFilter(method="filtrar_mis_registros")

    class Meta:
        model = RegistroEjecucion
        fields = ["proyecto", "tarea", "recurso", "periodicidad", "estado_aprobacion", "origen"]

    def filtrar_mis_registros(self, queryset, name, value):
        if not value:
            return queryset
        recurso = getattr(self.request.user, "recurso", None)
        if recurso is None:
            return queryset.none()
        return queryset.filter(recurso=recurso)


class FiltroGastoEjecutado(django_filters.FilterSet):
    class Meta:
        model = GastoEjecutado
        fields = ["proyecto", "rubro", "estado_aprobacion"]


class FiltroRegistroTrabajo(django_filters.FilterSet):
    fecha__gte = django_filters.DateFilter(field_name="fecha", lookup_expr="gte")
    fecha__lte = django_filters.DateFilter(field_name="fecha", lookup_expr="lte")
    proyecto = django_filters.UUIDFilter(field_name="tarea__proyecto")
    estado_aprobacion = django_filters.CharFilter(method="filtrar_estado")
    mis_registros = django_filters.BooleanFilter(method="filtrar_mis_registros")

    class Meta:
        model = RegistroTrabajo
        fields = ["tarea", "recurso", "origen"]

    def filtrar_estado(self, queryset, name, value):
        if value == "BORRADOR":
            # Un trabajo sin consolidar todavía cuenta como borrador.
            return queryset.filter(
                Q(registro__isnull=True) | Q(registro__estado_aprobacion="BORRADOR")
            )
        return queryset.filter(registro__estado_aprobacion=value)

    def filtrar_mis_registros(self, queryset, name, value):
        if not value:
            return queryset
        recurso = getattr(self.request.user, "recurso", None)
        if recurso is None:
            return queryset.none()
        return queryset.filter(recurso=recurso)
