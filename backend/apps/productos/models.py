from django.conf import settings
from django.db import models

from apps.catalogos.models import Area
from apps.core.choices import (
    CicloVidaProducto,
    CriticidadProducto,
    EstadoProductoCliente,
    TipoProducto,
)
from apps.core.models import ModeloBase


class Producto(ModeloBase):
    """Lo que un proyecto deja al terminar y que vive años: su hoja de vida
    (docs/plan/fase-16-hoja-de-vida-producto.md). Sus proyectos se enlazan por
    `Proyecto.producto`."""

    codigo = models.CharField(max_length=20)
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    proposito = models.TextField(blank=True)
    tipo = models.CharField(max_length=20, choices=TipoProducto.choices, default=TipoProducto.OTRO)
    ciclo_vida = models.CharField(
        max_length=20, choices=CicloVidaProducto.choices, default=CicloVidaProducto.EN_DESARROLLO
    )
    criticidad = models.CharField(
        max_length=10, choices=CriticidadProducto.choices, default=CriticidadProducto.MEDIA
    )
    area = models.ForeignKey(
        Area, null=True, blank=True, on_delete=models.SET_NULL, related_name="productos"
    )
    propietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="productos_propietario",
    )
    lider_tecnico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="productos_lider_tecnico",
    )
    version_actual = models.CharField(max_length=30, blank=True)
    fecha_produccion = models.DateField(null=True, blank=True)
    stack = models.TextField(blank=True)
    sla = models.TextField(blank=True)

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["codigo"], name="producto_codigo_unico"),
        ]

    def __str__(self):
        return f"{self.codigo} — {self.nombre}"


class Cliente(ModeloBase):
    nombre = models.CharField(max_length=200)
    nit = models.CharField(max_length=30, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    contacto_nombre = models.CharField(max_length=150, blank=True)
    contacto_correo = models.EmailField(blank=True)
    contacto_telefono = models.CharField(max_length=40, blank=True)

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["nombre"], name="cliente_nombre_unico"),
        ]

    def __str__(self):
        return self.nombre


class ProductoCliente(ModeloBase):
    """Qué cliente usa el producto, desde cuándo y con qué versión."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="clientes")
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="productos")
    desde = models.DateField(null=True, blank=True)
    version_entregada = models.CharField(max_length=30, blank=True)
    referencia_contrato = models.CharField(max_length=200, blank=True)
    estado = models.CharField(
        max_length=12, choices=EstadoProductoCliente.choices, default=EstadoProductoCliente.ACTIVO
    )
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "cliente del producto"
        verbose_name_plural = "clientes del producto"
        ordering = ["cliente__nombre"]
        constraints = [
            models.UniqueConstraint(fields=["producto", "cliente"], name="productocliente_unico"),
        ]

    def __str__(self):
        return f"{self.producto.codigo} · {self.cliente.nombre}"
