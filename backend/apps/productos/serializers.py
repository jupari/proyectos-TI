from urllib.parse import urlsplit

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.core.exceptions import ErrorArchivo
from apps.core.validators import validar_extension_archivo, validar_tamano_archivo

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
from .services import alertas_de_acceso, parece_contener_un_secreto


class ClienteSerializer(serializers.ModelSerializer):
    """El cliente con los productos que usa y el alias con el que los conoce."""

    productos = serializers.SerializerMethodField()

    class Meta:
        model = Cliente
        fields = [
            "id",
            "nombre",
            "nit",
            "sector",
            "contacto_nombre",
            "contacto_correo",
            "contacto_telefono",
            "productos",
            "activo",
        ]

    def get_productos(self, obj) -> list[dict]:
        return [
            {
                "id": str(a.id),
                "producto": str(a.producto_id),
                "producto_codigo": a.producto.codigo,
                "producto_nombre": a.producto.nombre,
                "alias": a.alias,
                "estado": a.estado,
            }
            for a in obj.productos.filter(activo=True, producto__activo=True).select_related(
                "producto"
            )
        ]


class ProductoClienteSerializer(serializers.ModelSerializer):
    cliente_nombre = serializers.CharField(source="cliente.nombre", read_only=True)

    class Meta:
        model = ProductoCliente
        fields = [
            "id",
            "producto",
            "cliente",
            "cliente_nombre",
            "alias",
            "desde",
            "version_entregada",
            "referencia_contrato",
            "estado",
            "notas",
            "activo",
        ]


class ProductoSerializer(serializers.ModelSerializer):
    """Trae los nombres ya resueltos, sus proyectos y sus clientes."""

    area_nombre = serializers.CharField(source="area.nombre", read_only=True, default=None)
    propietario_nombre = serializers.CharField(
        source="propietario.nombre_completo", read_only=True, default=None
    )
    lider_tecnico_nombre = serializers.CharField(
        source="lider_tecnico.nombre_completo", read_only=True, default=None
    )
    propietario_correo = serializers.CharField(
        source="propietario.email", read_only=True, default=None
    )
    proyectos = serializers.SerializerMethodField()
    clientes = serializers.SerializerMethodField()

    class Meta:
        model = Producto
        fields = [
            "id",
            "codigo",
            "nombre",
            "descripcion",
            "proposito",
            "tipo",
            "ciclo_vida",
            "criticidad",
            "area",
            "area_nombre",
            "propietario",
            "propietario_nombre",
            "propietario_correo",
            "lider_tecnico",
            "lider_tecnico_nombre",
            "version_actual",
            "fecha_produccion",
            "stack",
            "sla",
            "captura_url",
            "beneficios",
            "proyectos",
            "clientes",
            "activo",
        ]
        read_only_fields = ["id", "codigo"]

    def validate_captura_url(self, valor):
        return _sin_credenciales(valor)

    def validate_beneficios(self, valor):
        if not isinstance(valor, list) or len(valor) > 3:
            raise serializers.ValidationError("Indique como máximo 3 beneficios.")
        limpios = []
        for item in valor:
            if not isinstance(item, dict):
                raise serializers.ValidationError("Cada beneficio lleva título y texto.")
            titulo = str(item.get("titulo", "")).strip()[:100]
            texto = str(item.get("texto", "")).strip()[:300]
            if titulo or texto:
                limpios.append({"titulo": titulo, "texto": texto})
        return limpios

    def get_proyectos(self, obj) -> list[dict]:
        return [
            {"id": str(p.id), "codigo"
: p.codigo, "nombre": p.nombre, "estado": p.estado}
            for p in obj.proyectos.filter(activo=True).order_by("codigo")
        ]

    def get_clientes(self, obj) -> list[dict]:
        return ProductoClienteSerializer(
            obj.clientes.filter(activo=True).select_related("cliente"), many=True
        ).data


def _validar_tamano(archivo):
    """El tamaño se valida aparte para responder 413 (`ErrorArchivo`), como el expediente."""
    try:
        validar_tamano_archivo(archivo)
    except DjangoValidationError as exc:
        raise ErrorArchivo(exc.messages[0]) from exc
    return archivo


class DocumentoProductoSerializer(serializers.ModelSerializer):
    """Un documento es un archivo subido o un enlace al sitio donde ya vive (al menos uno)."""

    archivo = serializers.FileField(
        required=False,
        write_only=True,
        allow_empty_file=False,
        validators=[validar_extension_archivo],
    )
    tipo_etiqueta = serializers.CharField(source="get_tipo_display", read_only=True)
    tiene_archivo = serializers.SerializerMethodField()
    revisado_por_nombre = serializers.CharField(
        source="revisado_por.nombre_completo", read_only=True, default=None
    )

    class Meta:
        model = DocumentoProducto
        fields = [
            "id",
            "producto",
            "tipo",
            "tipo_etiqueta",
            "titulo",
            "descripcion",
            "archivo",
            "tiene_archivo",
            "enlace",
            "nombre_original",
            "tamano_bytes",
            "version",
            "es_version_vigente",
            "revisado_en",
            "revisado_por",
            "revisado_por_nombre",
            "creado_en",
        ]
        read_only_fields = [
            "id",
            "nombre_original",
            "tamano_bytes",
            "version",
            "es_version_vigente",
            "revisado_en",
            "revisado_por",
            "creado_en",
        ]
        extra_kwargs = {"enlace": {"required": False}}

    def get_tiene_archivo(self, obj) -> bool:
        return bool(obj.archivo)

    def validate_archivo(self, archivo):
        return _validar_tamano(archivo)

    def validate_enlace(self, enlace):
        if enlace and not enlace.lower().startswith(("http://", "https://")):
            raise serializers.ValidationError("El enlace debe empezar por http:// o https://.")
        return enlace

    def validate(self, attrs):
        if self.instance is None:
            if not attrs.get("archivo") and not attrs.get("enlace"):
                raise serializers.ValidationError(
                    {"enlace": ["Suba un archivo o indique el enlace donde está el documento."]}
                )
        elif "enlace" in attrs and not attrs["enlace"] and not self.instance.archivo:
            raise serializers.ValidationError(
                {"enlace": ["Un documento sin archivo necesita su enlace."]}
            )
        return attrs

    def create(self, validated_data):
        from .documentacion import guardar_documento_producto

        request = self.context.get("request")
        usuario = getattr(request, "user", None) if request else None
        return guardar_documento_producto(validated_data, usuario)

    def update(self, instance, validated_data):
        # El archivo solo cambia subiendo una versión nueva: así se conserva la historia.
        validated_data.pop("archivo", None)
        validated_data.pop("producto", None)
        validated_data.pop("tipo", None)
        return super().update(instance, validated_data)


class NuevaVersionDocumentoSerializer(serializers.Serializer):
    archivo = serializers.FileField(validators=[validar_extension_archivo])

    def validate_archivo(self, archivo):
        return _validar_tamano(archivo)


def _sin_credenciales(url):
    """Una URL no debe llevar usuario ni clave (`https://usuario:clave@sitio`): se guardaría
    en claro y quedaría en la bitácora."""
    if url and urlsplit(url).username is not None:
        raise serializers.ValidationError(
            "La dirección no debe incluir usuario ni clave; los accesos se registran aparte."
        )
    return url


def _sin_secretos(texto):
    if parece_contener_un_secreto(texto):
        raise serializers.ValidationError(
            "Parece que escribió una clave. No la guarde aquí: indique solo dónde está."
        )
    return texto


class RepositorioSerializer(serializers.ModelSerializer):
    proveedor_etiqueta = serializers.CharField(source="get_proveedor_display", read_only=True)
    rol_etiqueta = serializers.CharField(source="get_rol_display", read_only=True)

    class Meta:
        model = Repositorio
        fields = [
            "id",
            "producto",
            "nombre",
            "proveedor",
            "proveedor_etiqueta",
            "rol",
            "rol_etiqueta",
            "url",
            "rama_produccion",
            "url_ci",
            "notas",
            "activo",
        ]

    def validate_url(self, valor):
        return _sin_credenciales(valor)

    def validate_url_ci(self, valor):
        return _sin_credenciales(valor)


class VersionProductoSerializer(serializers.ModelSerializer):
    proyecto_codigo = serializers.CharField(source="proyecto.codigo", read_only=True, default=None)

    class Meta:
        model = VersionProducto
        fields = [
            "id",
            "producto",
            "version",
            "fecha",
            "notas",
            "proyecto",
            "proyecto_codigo",
            "activo",
        ]

    def validate(self, attrs):
        proyecto = attrs.get("proyecto")
        producto = attrs.get("producto") or (self.instance.producto if self.instance else None)
        if proyecto and producto and proyecto.producto_id != producto.id:
            raise serializers.ValidationError(
                {"proyecto": ["El proyecto no pertenece a este producto."]}
            )
        existentes = VersionProducto.objects.filter(
            producto=producto, version=attrs.get("version", getattr(self.instance, "version", None))
        )
        if self.instance:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise serializers.ValidationError({"version": ["Esa versión ya está registrada."]})
        return attrs


class InstalacionSerializer(serializers.ModelSerializer):
    ambiente_etiqueta = serializers.CharField(source="get_ambiente_display", read_only=True)
    alojamiento_etiqueta = serializers.CharField(source="get_alojamiento_display", read_only=True)
    cliente_nombre = serializers.CharField(source="cliente.nombre", read_only=True, default=None)
    responsable_nombre = serializers.CharField(
        source="responsable.nombre_completo", read_only=True, default=None
    )

    class Meta:
        model = Instalacion
        fields = [
            "id",
            "producto",
            "ambiente",
            "ambiente_etiqueta",
            "alojamiento",
            "alojamiento_etiqueta",
            "cliente",
            "cliente_nombre",
            "proveedor",
            "region",
            "url",
            "host",
            "version_desplegada",
            "fecha_ultimo_despliegue",
            "metodo_despliegue",
            "responsable",
            "responsable_nombre",
            "acceso_como_llegar",
            "notas",
            "activo",
        ]

    def validate_url(self, valor):
        return _sin_credenciales(valor)

    def validate_acceso_como_llegar(self, valor):
        return _sin_secretos(valor)

    def validate_notas(self, valor):
        return _sin_secretos(valor)

    def validate(self, attrs):
        alojamiento = attrs.get("alojamiento", getattr(self.instance, "alojamiento", None))
        cliente = attrs.get("cliente", getattr(self.instance, "cliente", None))
        if alojamiento == "CLIENTE" and cliente is None:
            raise serializers.ValidationError(
                {"cliente": ["Indique el cliente en cuya infraestructura está instalado."]}
            )
        return attrs


class ContactoProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactoProducto
        fields = [
            "id",
            "producto",
            "rol",
            "nombre",
            "correo",
            "telefono",
            "canal",
            "orden",
            "activo",
        ]


class AccesoSerializer(serializers.ModelSerializer):
    """Un acceso: qué es, con qué usuario y **dónde vive la clave**. No tiene campo de clave."""

    producto = serializers.UUIDField(source="instalacion.producto_id", read_only=True)
    instalacion_etiqueta = serializers.SerializerMethodField()
    tipo_etiqueta = serializers.CharField(source="get_tipo_display", read_only=True)
    responsable_nombre = serializers.CharField(
        source="responsable.nombre_completo", read_only=True, default=None
    )
    alertas = serializers.SerializerMethodField()

    class Meta:
        model = Acceso
        fields = [
            "id",
            "producto",
            "instalacion",
            "instalacion_etiqueta",
            "tipo",
            "tipo_etiqueta",
            "descripcion",
            "usuario",
            "donde_vive_la_clave",
            "responsable",
            "responsable_nombre",
            "ultima_rotacion",
            "vence_en",
            "alertas",
            "activo",
        ]

    def get_instalacion_etiqueta(self, obj) -> str:
        instalacion = obj.instalacion
        cliente = f" · {instalacion.cliente.nombre}" if instalacion.cliente_id else ""
        return f"{instalacion.get_ambiente_display()}{cliente}"

    def get_alertas(self, obj) -> list[str]:
        return alertas_de_acceso(obj)

    def validate_donde_vive_la_clave(self, valor):
        return _sin_secretos(valor)

    def validate_descripcion(self, valor):
        return _sin_secretos(valor)

    def validate_usuario(self, valor):
        return _sin_secretos(valor)
