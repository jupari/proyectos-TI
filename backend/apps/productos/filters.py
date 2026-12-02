import django_filters

from .models import (
    Acceso,
    Cliente,
    ContactoProducto,
    DocumentoProducto,
    Instalacion,
    Producto,
    ProductoCliente,
    Repositorio,
    VersionProducto,
)


class FiltroProducto(django_filters.FilterSet):
    cliente = django_filters.UUIDFilter(method="por_cliente")

    class Meta:
        model = Producto
        fields = ["tipo", "ciclo_vida", "criticidad", "area", "propietario", "lider_tecnico"]

    def por_cliente(self, queryset, nombre, valor):
        return queryset.filter(clientes__cliente_id=valor, clientes__activo=True).distinct()


class FiltroCliente(django_filters.FilterSet):
    class Meta:
        model = Cliente
        fields = ["sector"]


class FiltroProductoCliente(django_filters.FilterSet):
    class Meta:
        model = ProductoCliente
        fields = ["producto", "cliente", "estado"]


class FiltroDocumentoProducto(django_filters.FilterSet):
    class Meta:
        model = DocumentoProducto
        fields = ["producto", "tipo"]


class FiltroRepositorio(django_filters.FilterSet):
    class Meta:
        model = Repositorio
        fields = ["producto", "rol", "proveedor"]


class FiltroVersionProducto(django_filters.FilterSet):
    class Meta:
        model = VersionProducto
        fields = ["producto", "proyecto"]


class FiltroInstalacion(django_filters.FilterSet):
    class Meta:
        model = Instalacion
        fields = ["producto", "ambiente", "alojamiento", "cliente"]


class FiltroContactoProducto(django_filters.FilterSet):
    class Meta:
        model = ContactoProducto
        fields = ["producto"]


class FiltroAcceso(django_filters.FilterSet):
    producto = django_filters.UUIDFilter(field_name="instalacion__producto")

    class Meta:
        model = Acceso
        fields = ["instalacion", "tipo", "responsable"]
