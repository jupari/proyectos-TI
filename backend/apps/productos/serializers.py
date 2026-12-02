from rest_framework import serializers

from .models import Cliente, Producto, ProductoCliente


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
