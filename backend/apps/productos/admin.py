from django.contrib import admin

from .models import Cliente, DocumentoProducto, Producto, ProductoCliente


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
