from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    DependenciaTareaViewSet,
    TableroProyectoView,
    TableroTarjetasView,
    TareaViewSet,
)

router = DefaultRouter()
router.register("tareas", TareaViewSet, basename="tarea")
router.register("dependencias-tarea", DependenciaTareaViewSet, basename="dependencia-tarea")

urlpatterns = [
    path(
        "proyectos/<uuid:proyecto_id>/tablero/",
        TableroProyectoView.as_view(),
        name="tablero-proyecto",
    ),
    path(
        "proyectos/<uuid:proyecto_id>/tablero/tarjetas/",
        TableroTarjetasView.as_view(),
        name="tablero-tarjetas",
    ),
    *router.urls,
]
