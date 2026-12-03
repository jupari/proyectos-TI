import uuid

from django.conf import settings
from django.db import models

from apps.catalogos.models import Area
from apps.core.choices import (
    AlojamientoInstalacion,
    AmbienteInstalacion,
    CicloVidaProducto,
    CriticidadProducto,
    EstadoProductoCliente,
    ProveedorRepositorio,
    RolRepositorio,
    TipoAcceso,
    TipoDocumentoProducto,
    TipoProducto,
)
from apps.core.models import ModeloBase
from apps.core.validators import validar_extension_archivo, validar_tamano_archivo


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
    # Vitrina del producto: imagen por enlace (los archivos subidos no persisten en Render free)
    # y hasta 3 beneficios clave, cada uno `{"titulo": ..., "texto": ...}`.
    captura_url = models.URLField(max_length=500, blank=True)
    beneficios = models.JSONField(default=list, blank=True)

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
    # Cómo llama este cliente a la aplicación (p. ej. «Portal Acme»); el producto es el mismo.
    alias = models.CharField(max_length=150, blank=True)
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


def ruta_archivo_producto(instance, nombre_original):
    extension = nombre_original.rsplit(".", 1)[-1] if "." in nombre_original else ""
    return f"productos/{instance.producto_id}/{uuid.uuid4()}.{extension}"


class DocumentoProducto(ModeloBase):
    """Un documento de la hoja de vida: un archivo subido o un enlace al sitio donde ya vive
    (Confluence, SharePoint, la wiki del repositorio). Un archivo se versiona; un enlace, no."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="documentos")
    tipo = models.CharField(max_length=30, choices=TipoDocumentoProducto.choices)
    titulo = models.CharField(max_length=250)
    descripcion = models.TextField(blank=True)
    archivo = models.FileField(
        upload_to=ruta_archivo_producto,
        blank=True,
        validators=[validar_extension_archivo, validar_tamano_archivo],
    )
    enlace = models.URLField(max_length=500, blank=True)
    nombre_original = models.CharField(max_length=250, blank=True)
    mime = models.CharField(max_length=120, blank=True)
    tamano_bytes = models.BigIntegerField(default=0)
    hash_sha256 = models.CharField(max_length=64, blank=True)
    version = models.PositiveIntegerField(default=1)
    documento_padre = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="versiones"
    )
    es_version_vigente = models.BooleanField(default=True)
    revisado_en = models.DateField(null=True, blank=True)
    revisado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="documentos_producto_revisados",
    )

    class Meta:
        verbose_name = "documento del producto"
        verbose_name_plural = "documentos del producto"
        ordering = ["producto", "tipo", "-creado_en"]
        indexes = [models.Index(fields=["producto", "tipo"])]

    def __str__(self):
        return f"{self.producto.codigo} — {self.titulo} (v{self.version})"


class Repositorio(ModeloBase):
    """Dónde está el código del producto. La URL nunca lleva credenciales."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="repositorios")
    nombre = models.CharField(max_length=150)
    proveedor = models.CharField(
        max_length=20, choices=ProveedorRepositorio.choices, default=ProveedorRepositorio.GITHUB
    )
    rol = models.CharField(
        max_length=20, choices=RolRepositorio.choices, default=RolRepositorio.BACKEND
    )
    url = models.URLField(max_length=500)
    rama_produccion = models.CharField(max_length=100, blank=True)
    url_ci = models.URLField(max_length=500, blank=True)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "repositorio"
        verbose_name_plural = "repositorios"
        ordering = ["producto", "rol", "nombre"]

    def __str__(self):
        return f"{self.producto.codigo} · {self.nombre}"


class VersionProducto(ModeloBase):
    """Una versión publicada del producto y el proyecto que la produjo."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="versiones")
    version = models.CharField(max_length=30)
    fecha = models.DateField()
    notas = models.TextField(blank=True)
    proyecto = models.ForeignKey(
        "proyectos.Proyecto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="versiones_producto",
    )

    class Meta:
        verbose_name = "versión del producto"
        verbose_name_plural = "versiones del producto"
        ordering = ["producto", "-fecha", "-creado_en"]
        constraints = [
            models.UniqueConstraint(fields=["producto", "version"], name="versionproducto_unica"),
        ]

    def __str__(self):
        return f"{self.producto.codigo} v{self.version}"


class Instalacion(ModeloBase):
    """Dónde corre el producto: un ambiente, propio, en la nube o en infraestructura de un cliente.
    No guarda claves: los accesos y dónde vive cada clave se registran aparte (fase 5)."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="instalaciones")
    ambiente = models.CharField(
        max_length=15, choices=AmbienteInstalacion.choices, default=AmbienteInstalacion.PRODUCCION
    )
    alojamiento = models.CharField(
        max_length=10, choices=AlojamientoInstalacion.choices, default=AlojamientoInstalacion.PROPIA
    )
    cliente = models.ForeignKey(
        Cliente, null=True, blank=True, on_delete=models.SET_NULL, related_name="instalaciones"
    )
    proveedor = models.CharField(max_length=100, blank=True)
    region = models.CharField(max_length=100, blank=True)
    url = models.URLField(max_length=500, blank=True)
    host = models.CharField(max_length=200, blank=True)
    version_desplegada = models.CharField(max_length=30, blank=True)
    fecha_ultimo_despliegue = models.DateField(null=True, blank=True)
    metodo_despliegue = models.CharField(max_length=150, blank=True)
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="instalaciones_responsable",
    )
    acceso_como_llegar = models.TextField(blank=True)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "instalación"
        verbose_name_plural = "instalaciones"
        ordering = ["producto", "ambiente", "cliente__nombre"]

    def __str__(self):
        return f"{self.producto.codigo} · {self.get_ambiente_display()}"


class ContactoProducto(ModeloBase):
    """Quién atiende el producto y cómo escalar. Solo contactos de trabajo."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="contactos")
    rol = models.CharField(max_length=100)
    nombre = models.CharField(max_length=150)
    correo = models.EmailField(blank=True)
    telefono = models.CharField(max_length=40, blank=True)
    canal = models.CharField(max_length=150, blank=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "contacto del producto"
        verbose_name_plural = "contactos del producto"
        ordering = ["producto", "orden", "rol"]

    def __str__(self):
        return f"{self.producto.codigo} · {self.rol}: {self.nombre}"


class Acceso(ModeloBase):
    """Un acceso a una instalación y **dónde vive su clave**. Nunca guarda la clave: ni este modelo
    tiene un campo para ella, ni la API acepta algo que parezca una (docs/plan/fase-16: «Decisión
    central: las credenciales»)."""

    instalacion = models.ForeignKey(Instalacion, on_delete=models.CASCADE, related_name="accesos")
    tipo = models.CharField(max_length=20, choices=TipoAcceso.choices, default=TipoAcceso.SERVIDOR)
    descripcion = models.CharField(max_length=200, blank=True)
    usuario = models.CharField(max_length=150)
    donde_vive_la_clave = models.CharField(max_length=250)
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="accesos_responsable",
    )
    ultima_rotacion = models.DateField(null=True, blank=True)
    vence_en = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "acceso"
        verbose_name_plural = "accesos"
        ordering = ["instalacion", "tipo", "usuario"]

    def __str__(self):
        return f"{self.instalacion} · {self.get_tipo_display()} · {self.usuario}"
