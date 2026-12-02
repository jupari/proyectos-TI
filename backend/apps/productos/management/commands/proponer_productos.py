from django.core.management.base import BaseCommand

from apps.productos.services import crear_productos_desde_proyectos, proyectos_candidatos_a_producto


class Command(BaseCommand):
    help = (
        "Lista los proyectos que ya viven en producción o soporte y no tienen producto. "
        "Con --crear, crea el producto de cada uno con los datos del proyecto, para que se revise "
        "y complete después (docs/plan/fase-16-hoja-de-vida-producto.md)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--crear", action="store_true", help="Crea los productos (sin esto solo lista)."
        )
        parser.add_argument(
            "--incluir-cerrados",
            action="store_true",
            help="Incluye también los proyectos en estado Cerrado.",
        )

    def handle(self, *args, **opciones):
        candidatos = list(proyectos_candidatos_a_producto(opciones["incluir_cerrados"]))
        if not candidatos:
            self.stdout.write("No hay proyectos sin producto en producción o soporte.")
            return

        for proyecto in candidatos:
            self.stdout.write(f"{proyecto.codigo}  {proyecto.estado:<20}  {proyecto.nombre}")

        if not opciones["crear"]:
            self.stdout.write(
                self.style.WARNING(
                    f"\n{len(candidatos)} proyecto(s). Para crear sus productos, use --crear."
                )
            )
            return

        creados, _omitidos = crear_productos_desde_proyectos(candidatos)
        self.stdout.write(self.style.SUCCESS(f"\nSe crearon {len(creados)} producto(s)."))
        for fila in creados:
            self.stdout.write(f"  {fila['proyecto']} → {fila['producto']}")
