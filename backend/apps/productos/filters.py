import django_filters

from .models import Cliente, DocumentoProducto, Producto, ProductoCliente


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
