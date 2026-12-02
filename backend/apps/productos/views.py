from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.core.permissions import EsPmoOAdminOSoloLectura
from apps.core.views import ViewSetBase

from .filters import FiltroCliente, FiltroProducto, FiltroProductoCliente
from .models import Cliente, Producto, ProductoCliente
from .serializers import ClienteSerializer, ProductoClienteSerializer, ProductoSerializer
from .services import crear_producto


class ProductoViewSet(ViewSetBase):
    queryset = Producto.objects.select_related("area", "propietario", "lider_tecnico")
    serializer_lectura_class = ProductoSerializer
    serializer_escritura_class = ProductoSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroProducto
    search_fields = ["codigo", "nombre", "descripcion"]
    ordering_fields = ["codigo", "nombre", "ciclo_vida", "criticidad", "fecha_produccion"]

    def perform_create(self, serializer):
        serializer.instance = crear_producto(**serializer.validated_data)


class ClienteViewSet(ViewSetBase):
    queryset = Cliente.objects.all()
    serializer_lectura_class = ClienteSerializer
    serializer_escritura_class = ClienteSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroCliente
    search_fields = ["nombre", "nit", "sector"]
    ordering_fields = ["nombre", "sector"]


class ProductoClienteViewSet(ViewSetBase):
    queryset = ProductoCliente.objects.select_related("producto", "cliente")
    serializer_lectura_class = ProductoClienteSerializer
    serializer_escritura_class = ProductoClienteSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroProductoCliente
    ordering_fields = ["desde", "estado"]

    def _guardar(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError(
                {"cliente": ["Ese cliente ya está asociado a este producto."]}
            ) from exc

    def perform_create(self, serializer):
        self._guardar(serializer)

    def perform_update(self, serializer):
        self._guardar(serializer)
