import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { AuthService } from '../../../core/auth/auth.service';
import {
  ETIQUETAS_CICLO_VIDA_PRODUCTO,
  ETIQUETAS_CRITICIDAD_PRODUCTO,
  ETIQUETAS_TIPO_PRODUCTO,
  CandidatoProducto,
  ETIQUETAS_ESTADO_PROYECTO,
  Producto,
  RespuestaPaginada,
  ResumenAlertasAccesos,
} from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { EtiquetaEnumPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Boton } from '../../../shared/ui/boton/boton';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { Switch } from '../../../shared/ui/switch/switch';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { AccesosService, ProductosService } from '../data/productos.service';

function opciones(etiquetas: Record<string, string>): OpcionSelect[] {
  return Object.entries(etiquetas).map(([valor, etiqueta]) => ({ valor, etiqueta }));
}

const PORTADAS = ['#1E3A8A', '#0F766E', '#4338CA', '#9A3412', '#334155', '#0E7490'];

/** Catálogo de productos: lo que dejan los proyectos y cada uno con su hoja de vida. */
@Component({
  selector: 'app-lista-productos',
  templateUrl: './lista.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, Boton, Badge, Input, Modal, Select, Switch, EtiquetaEnumPipe],
})
export class ListaProductos {
  private readonly productosService = inject(ProductosService);
  private readonly accesosService = inject(AccesosService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly ruta = inject(ActivatedRoute);

  protected readonly ETIQUETAS_CICLO_VIDA_PRODUCTO = ETIQUETAS_CICLO_VIDA_PRODUCTO;
  protected readonly ETIQUETAS_ESTADO_PROYECTO: Record<string, string> = ETIQUETAS_ESTADO_PROYECTO;
  protected readonly ETIQUETAS_TIPO_PRODUCTO = ETIQUETAS_TIPO_PRODUCTO;
  protected readonly ETIQUETAS_CRITICIDAD_PRODUCTO = ETIQUETAS_CRITICIDAD_PRODUCTO;

  protected readonly cargando = signal(false);
  protected readonly respuesta = signal<RespuestaPaginada<Producto> | null>(null);
  protected readonly paginaActual = signal(1);

  protected readonly busqueda = signal('');
  protected readonly cicloVida = signal<string | null>(null);
  protected readonly tipo = signal<string | null>(null);
  protected readonly criticidad = signal<string | null>(null);
  /** Llega por la URL desde la tarjeta del tablero. */
  protected readonly docIncompleta = signal(
    this.ruta.snapshot.queryParamMap.get('documentacion_incompleta') === 'true',
  );

  protected readonly opcionesCicloVida = opciones(ETIQUETAS_CICLO_VIDA_PRODUCTO);
  protected readonly opcionesTipo = opciones(ETIQUETAS_TIPO_PRODUCTO);
  protected readonly opcionesCriticidad = opciones(ETIQUETAS_CRITICIDAD_PRODUCTO);

  protected readonly puedeCrear = computed(() => this.auth.tienePermiso('productos.crear'));

  // --- Convertir en productos los proyectos que ya están en producción o soporte ------------
  protected readonly dialogoMigracionAbierto = signal(false);
  protected readonly cargandoCandidatos = signal(false);
  protected readonly candidatos = signal<CandidatoProducto[]>([]);
  protected readonly seleccionados = signal<ReadonlySet<string>>(new Set());
  protected readonly incluirCerrados = signal(false);
  protected readonly creando = signal(false);

  protected abrirMigracion(): void {
    this.dialogoMigracionAbierto.set(true);
    this.cargarCandidatos();
  }

  protected cerrarMigracion(): void {
    this.dialogoMigracionAbierto.set(false);
  }

  protected cambiarIncluirCerrados(valor: boolean): void {
    this.incluirCerrados.set(valor);
    this.cargarCandidatos();
  }

  private cargarCandidatos(): void {
    this.cargandoCandidatos.set(true);
    this.productosService.candidatosDesdeProyectos(this.incluirCerrados()).subscribe({
      next: (filas) => {
        this.candidatos.set(filas);
        this.seleccionados.set(new Set(filas.map((f) => f.id)));
        this.cargandoCandidatos.set(false);
      },
      error: () => {
        this.cargandoCandidatos.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo cargar la lista de proyectos.' });
      },
    });
  }

  protected alternarSeleccion(id: string): void {
    const copia = new Set(this.seleccionados());
    if (copia.has(id)) copia.delete(id);
    else copia.add(id);
    this.seleccionados.set(copia);
  }

  protected crearProductos(): void {
    const ids = [...this.seleccionados()];
    if (ids.length === 0) return;
    this.creando.set(true);
    this.productosService.crearDesdeProyectos(ids).subscribe({
      next: (resultado) => {
        this.creando.set(false);
        this.dialogoMigracionAbierto.set(false);
        this.toast.mostrar({
          tipo: 'exito',
          mensaje: `Se crearon ${resultado.creados.length} producto(s). Revíselos y complete su hoja de vida.`,
        });
        this.cargar();
      },
      error: () => {
        this.creando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudieron crear los productos.' });
      },
    });
  }

  protected readonly vista = signal<'mosaico' | 'carrusel'>('mosaico');
  protected readonly indice = signal(0);
  protected readonly productos = computed(() => this.respuesta()?.results ?? []);
  protected readonly totalPaginas = computed(() =>
    Math.max(1, Math.ceil((this.respuesta()?.count ?? 0) / 25)),
  );

  protected cambiarVista(vista: 'mosaico' | 'carrusel'): void {
    this.vista.set(vista);
    this.indice.set(0);
  }

  protected mover(paso: number): void {
    const maximo = Math.max(0, this.productos().length - 1);
    this.indice.set(Math.min(maximo, Math.max(0, this.indice() + paso)));
  }

  /** Color de portada estable por producto (el mismo código siempre da el mismo color). */
  protected portada(producto: Producto): string {
    let suma = 0;
    for (const c of producto.codigo) suma += c.charCodeAt(0);
    const color = PORTADAS[suma % PORTADAS.length];
    return color;
  }

  /** Círculos suaves sobre el color de fondo (van en `background-image`, el color aparte). */
  protected readonly brillo =
    'radial-gradient(circle at 85% 20%, rgba(255,255,255,.16) 0 60px, transparent 61px), radial-gradient(circle at 100% 100%, rgba(255,255,255,.08) 0 110px, transparent 111px)';

  protected monograma(nombre: string): string {
    return nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
  }

  /** Accesos vencidos o sin responsable; solo para quien puede verlos. */
  protected readonly alertasAccesos = signal<ResumenAlertasAccesos | null>(null);

  constructor() {
    this.cargar();
    if (this.auth.tienePermiso('productos.accesos')) {
      this.accesosService.alertas().subscribe({
        next: (resumen) => this.alertasAccesos.set(resumen),
        error: () => this.alertasAccesos.set(null),
      });
    }
  }

  protected cargar(): void {
    this.cargando.set(true);
    this.productosService
      .listar({
        search: this.busqueda() || undefined,
        ciclo_vida: this.cicloVida() ?? undefined,
        tipo: this.tipo() ?? undefined,
        criticidad: this.criticidad() ?? undefined,
        documentacion_incompleta: this.docIncompleta() || undefined,
        page: this.paginaActual() > 1 ? this.paginaActual() : undefined,
      })
      .subscribe({
        next: (respuesta) => {
          this.respuesta.set(respuesta);
          this.cargando.set(false);
        },
        error: () => {
          this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo cargar los productos.' });
          this.cargando.set(false);
        },
      });
  }

  protected aplicarFiltros(): void {
    this.paginaActual.set(1);
    this.indice.set(0);
    this.cargar();
  }

  protected alCambiarPagina(pagina: number): void {
    this.paginaActual.set(pagina);
    this.cargar();
  }

  protected limpiarFiltros(): void {
    this.busqueda.set('');
    this.cicloVida.set(null);
    this.tipo.set(null);
    this.criticidad.set(null);
    this.docIncompleta.set(false);
    this.aplicarFiltros();
  }
}
