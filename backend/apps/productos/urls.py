from rest_framework.routers import DefaultRouter

from .views import (
    ClienteViewSet,
    DocumentoProductoViewSet,
    ProductoClienteViewSet,
    ProductoViewSet,
)

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")
router.register("clientes", ClienteViewSet, basename="cliente")
router.register("clientes-producto", ProductoClienteViewSet, basename="cliente-producto")
router.register("documentos-producto", DocumentoProductoViewSet, basename="documento-producto")

urlpatterns = router.urls
