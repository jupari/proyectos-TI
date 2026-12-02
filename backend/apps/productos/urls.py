from rest_framework.routers import DefaultRouter

from .views import (
    AccesoViewSet,
    ClienteViewSet,
    ContactoProductoViewSet,
    DocumentoProductoViewSet,
    InstalacionViewSet,
    ProductoClienteViewSet,
    ProductoViewSet,
    RepositorioViewSet,
    VersionProductoViewSet,
)

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")
router.register("clientes", ClienteViewSet, basename="cliente")
router.register("clientes-producto", ProductoClienteViewSet, basename="cliente-producto")
router.register("documentos-producto", DocumentoProductoViewSet, basename="documento-producto")
router.register("repositorios", RepositorioViewSet, basename="repositorio")
router.register("versiones-producto", VersionProductoViewSet, basename="version-producto")
router.register("instalaciones", InstalacionViewSet, basename="instalacion")
router.register("contactos-producto", ContactoProductoViewSet, basename="contacto-producto")
router.register("accesos", AccesoViewSet, basename="acceso")

urlpatterns = router.urls
