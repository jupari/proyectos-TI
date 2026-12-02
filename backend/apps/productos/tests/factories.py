import factory

from apps.productos.models import Cliente, Producto, ProductoCliente


class ProductoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Producto
        django_get_or_create = ["codigo"]

    codigo = factory.Sequence(lambda n: f"PRD-{n + 1:04d}")
    nombre = factory.Sequence(lambda n: f"Producto {n}")


class ClienteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Cliente
        django_get_or_create = ["nombre"]

    nombre = factory.Sequence(lambda n: f"Cliente {n}")


class ProductoClienteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProductoCliente
        django_get_or_create = ["producto", "cliente"]

    producto = factory.SubFactory(ProductoFactory)
    cliente = factory.SubFactory(ClienteFactory)
