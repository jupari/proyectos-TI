from django.db import migrations


def reparar_avance(apps, schema_editor):
    """El formulario de proyecto reiniciaba `avance_reportado` a 0 cada vez que se guardaba
    (error ya corregido). El avance de un proyecto solo debe cambiar al publicar un
    seguimiento, o por sus tareas si tiene `avance_desde_tareas`; así que se vuelve a
    tomar el del último seguimiento publicado. Donde ya coinciden no cambia nada."""
    Proyecto = apps.get_model("proyectos", "Proyecto")
    Seguimiento = apps.get_model("seguimiento", "Seguimiento")

    for proyecto in Proyecto.objects.filter(avance_desde_tareas=False):
        ultimo = (
            Seguimiento.objects.filter(proyecto=proyecto, estado="PUBLICADO", activo=True)
            .order_by("-fecha_corte", "-publicado_en", "-creado_en")
            .first()
        )
        if ultimo is not None and ultimo.avance_reportado != proyecto.avance_reportado:
            # update(): es una corrección de datos, no una edición que deba quedar en la bitácora.
            Proyecto.objects.filter(pk=proyecto.pk).update(avance_reportado=ultimo.avance_reportado)


class Migration(migrations.Migration):

    dependencies = [
        ("proyectos", "0007_avance_desde_tareas"),
        ("seguimiento", "0002_compromisoseguimiento_tarea"),
    ]

    operations = [
        migrations.RunPython(reparar_avance, migrations.RunPython.noop),
    ]
