from django.contrib import admin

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


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ["codigo", "nombre", "ciclo_vida", "criticidad", "activo"]
    list_filter = ["ciclo_vida", "tipo", "criticidad", "activo"]
    search_fields = ["codigo", "nombre"]
    readonly_fields = ["creado_en", "actualizado_en"]


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ["nombre", "nit", "sector", "activo"]
    search_fields = ["nombre", "nit"]


@admin.register(ProductoCliente)
class ProductoClienteAdmin(admin.ModelAdmin):
    list_display = ["producto", "cliente", "estado", "desde"]
    list_filter = ["estado"]


@admin.register(DocumentoProducto)
class DocumentoProductoAdmin(admin.ModelAdmin):
    list_display = ["producto", "tipo", "titulo", "version", "es_version_vigente"]
    list_filter = ["tipo", "es_version_vigente"]
    search_fields = ["titulo", "producto__nombre"]


@admin.register(Repositorio)
class RepositorioAdmin(admin.ModelAdmin):
    list_display = ["producto", "nombre", "rol", "proveedor"]
    list_filter = ["rol", "proveedor"]
    search_fields = ["nombre", "producto__nombre"]


@admin.register(VersionProducto)
class VersionProductoAdmin(admin.ModelAdmin):
    list_display = ["producto", "version", "fecha"]
    search_fields = ["producto__nombre", "version"]


@admin.register(Instalacion)
class InstalacionAdmin(admin.ModelAdmin):
    list_display = ["producto", "ambiente", "alojamiento", "cliente", "version_desplegada"]
    list_filter = ["ambiente", "alojamiento"]
    search_fields = ["producto__nombre", "cliente__nombre"]


@admin.register(ContactoProducto)
class ContactoProductoAdmin(admin.ModelAdmin):
    list_display = ["producto", "rol", "nombre"]
    search_fields = ["producto__nombre", "nombre"]


@admin.register(Acceso)
class AccesoAdmin(admin.ModelAdmin):
    list_display = ["instalacion", "tipo", "usuario", "responsable", "ultima_rotacion", "vence_en"]
    list_filter = ["tipo"]
    search_fields = ["usuario", "instalacion__producto__nombre"]
