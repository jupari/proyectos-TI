from django.db import IntegrityError, transaction
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.permissions import EsPmoOAdminOSoloLectura
from apps.core.roles import codigos_roles_de
from apps.core.views import ViewSetBase

from .excel import excel_de_historia
from .filters import FiltroCliente, FiltroProducto, FiltroProductoCliente
from .historia import historia_horas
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

    def _historia(self, request):
        con_costos = bool(codigos_roles_de(request.user) & {"ADMIN", "PMO"})
        return historia_horas(self.get_object(), con_costos=con_costos)

    @extend_schema(
        summary="Historia de horas del producto",
        description="Horas aprobadas de todos los proyectos del producto, por mes, proyecto, "
        "persona y perfil. Construcción y mantenimiento se separan por la fecha de puesta en "
        "producción. Los valores en dinero solo se incluyen para ADMIN y PMO.",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"], url_path="historia-horas")
    def historia_horas_action(self, request, pk=None):
        return Response(self._historia(request))

    @extend_schema(
        summary="Exporta a Excel la historia de horas del producto",
        responses={(200, "application/octet-stream"): bytes},
    )
    @action(detail=True, methods=["get"], url_path="historia-horas/exportar")
    def exportar_historia_horas(self, request, pk=None):
        datos = self._historia(request)
        respuesta = HttpResponse(
            excel_de_historia(datos),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        codigo = datos["producto"]["codigo"]
        respuesta["Content-Disposition"] = f'attachment; filename="historia-horas-{codigo}.xlsx"'
        return respuesta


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
