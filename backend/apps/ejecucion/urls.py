from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ConfiguracionImportacionJiraView,
    CronometroDetenerView,
    CronometroView,
    GastoEjecutadoViewSet,
    ImportarHorasJiraView,
    ImportarTareasJiraView,
    IntegracionJiraProyectosView,
    PersonasJiraSinMapearView,
    RegistroEjecucionViewSet,
    RegistroTrabajoViewSet,
    SimularImportacionTareasJiraView,
    TiempoTrabajadoView,
)

router = DefaultRouter()
router.register("registros-ejecucion", RegistroEjecucionViewSet, basename="registro-ejecucion")
router.register("registros-trabajo", RegistroTrabajoViewSet, basename="registro-trabajo")
router.register("gastos-ejecutados", GastoEjecutadoViewSet, basename="gasto-ejecutado")

urlpatterns = [
    path("cronometro/", CronometroView.as_view(), name="cronometro"),
    path(
        "proyectos/<uuid:proyecto_id>/tiempo-trabajado/",
        TiempoTrabajadoView.as_view(),
        name="tiempo-trabajado",
    ),
    path("cronometro/detener/", CronometroDetenerView.as_view(), name="cronometro-detener"),
    path(
        "integraciones/jira/proyectos/",
        IntegracionJiraProyectosView.as_view(),
        name="integracion-jira-proyectos",
    ),
    path(
        "configuracion-importacion-jira/",
        ConfiguracionImportacionJiraView.as_view(),
        name="configuracion-importacion-jira",
    ),
    path(
        "integraciones/jira/importar/",
        ImportarHorasJiraView.as_view(),
        name="integracion-jira-importar",
    ),
    path(
        "integraciones/jira/personas-sin-mapear/",
        PersonasJiraSinMapearView.as_view(),
        name="integracion-jira-personas-sin-mapear",
    ),
    path(
        "integraciones/jira/tareas/simular/",
        SimularImportacionTareasJiraView.as_view(),
        name="integracion-jira-tareas-simular",
    ),
    path(
        "integraciones/jira/tareas/importar/",
        ImportarTareasJiraView.as_view(),
        name="integracion-jira-tareas-importar",
    ),
    *router.urls,
]
