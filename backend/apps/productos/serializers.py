from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.core.exceptions import ErrorArchivo
from apps.core.validators import validar_extension_archivo, validar_tamano_archivo

from .models import Cliente, DocumentoProducto, Producto, ProductoCliente


class ClienteSerializer(serializers.ModelSerializer):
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
            "activo",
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
            "lider_tecnico",
            "lider_tecnico_nombre",
            "version_actual",
            "fecha_produccion",
            "stack",
            "sla",
            "proyectos",
            "clientes",
            "activo",
        ]
        read_only_fields = ["id", "codigo"]

    def get_proyectos(self, obj) -> list[dict]:
        return [
            {"id": str(p.id), "codigo": p.codigo, "nombre": p.nombre, "estado": p.estado}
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
