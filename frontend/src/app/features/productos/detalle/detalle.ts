import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { AuthService } from '../../../core/auth/auth.service';
import {
  ClienteProducto,
  ErrorApi,
  ETIQUETAS_CICLO_VIDA_PRODUCTO,
  ETIQUETAS_CRITICIDAD_PRODUCTO,
  ETIQUETAS_ESTADO_PRODUCTO_CLIENTE,
  ETIQUETAS_ESTADO_PROYECTO,
  ETIQUETAS_TIPO_PRODUCTO,
  Producto,
} from '../../../core/models';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { EtiquetaEnumPipe, FechaCortaPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Boton } from '../../../shared/ui/boton/boton';
import { Card } from '../../../shared/ui/card/card';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { EstadoVacio } from '../../../shared/ui/estado-vacio/estado-vacio';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { PestanaTab } from '../../../shared/ui/tabs/tabs';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { ClientesProductoService, ClientesService, ProductosService } from '../data/productos.service';
import { AccesosProducto } from './accesos/accesos';
import { DocumentacionProducto } from './documentacion/documentacion';
import { HistoriaHorasProducto } from './historia-horas/historia-horas';
import { OperacionProducto } from './operacion/operacion';

const PESTANAS: PestanaTab[] = [
  { id: 'datos', etiqueta: 'Datos' },
  { id: 'horas', etiqueta: 'Historia de horas' },
  { id: 'documentacion', etiqueta: 'Documentación' },
  { id: 'operacion', etiqueta: 'Operación' },
];

const SUBTITULOS: Record<string, string> = {
  datos: 'Proyectos y clientes',
  horas: 'Esfuerzo invertido por periodo',
  documentacion: 'Manuales y arquitectura',
  operacion: 'Versiones, instalaciones y soporte',
  accesos: 'Ambientes y permisos',
};

function iniciales(nombre: string): string {
  return nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
}

function opciones(etiquetas: Record<string, string>): OpcionSelect[] {
  return Object.entries(etiquetas).map(([valor, etiqueta]) => ({ valor, etiqueta }));
}

/** Ficha del producto: sus datos, los proyectos que lo construyeron y los clientes que lo usan.
 * Las demás pestañas de la hoja de vida (horas, documentación, instalaciones) llegan en las
 * siguientes partes de la fase 16. */
@Component({
  selector: 'app-detalle-producto',
  templateUrl: './detalle.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    RouterLink,
    Badge,
    Boton,
    Card,
    Datepicker,
    EstadoVacio,
    Input,
    Modal,
    Select,
    DocumentacionProducto,
    HistoriaHorasProducto,
    OperacionProducto,
    AccesosProducto,
    EtiquetaEnumPipe,
    FechaCortaPipe,
  ],
})
export class DetalleProducto {
  private readonly productosService = inject(ProductosService);
  private readonly clientesService = inject(ClientesService);
  private readonly clientesProductoService = inject(ClientesProductoService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);
  private readonly ruta = inject(ActivatedRoute);
  private readonly router = inject(Router);

  protected readonly ETIQUETAS_CICLO_VIDA_PRODUCTO = ETIQUETAS_CICLO_VIDA_PRODUCTO;
  protected readonly ETIQUETAS_CRITICIDAD_PRODUCTO = ETIQUETAS_CRITICIDAD_PRODUCTO;
  protected readonly ETIQUETAS_ESTADO_PRODUCTO_CLIENTE = ETIQUETAS_ESTADO_PRODUCTO_CLIENTE;
  protected readonly ETIQUETAS_ESTADO_PROYECTO = ETIQUETAS_ESTADO_PROYECTO;
  protected readonly ETIQUETAS_TIPO_PRODUCTO = ETIQUETAS_TIPO_PRODUCTO;

  protected readonly pestanaActiva = signal('datos');
  protected readonly encodeURIComponent = encodeURIComponent;

  private readonly id = this.ruta.snapshot.paramMap.get('id')!;
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly producto = signal<Producto | null>(null);

  protected readonly puedeEditar = computed(() => this.auth.tienePermiso('productos.editar'));
  protected readonly exportando = signal<'pdf' | 'yaml' | null>(null);

  protected exportar(tipo: 'pdf' | 'yaml'): void {
    const actual = this.producto();
    if (!actual) return;
    this.exportando.set(tipo);
    const peticion =
      tipo === 'pdf'
        ? this.productosService.exportarHojaDeVida(actual.id)
        : this.productosService.catalogInfo(actual.id);
    peticion.subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const enlace = document.createElement('a');
        enlace.href = url;
        enlace.download = tipo === 'pdf' ? `hoja-de-vida-${actual.codigo}.pdf` : 'catalog-info.yaml';
        enlace.click();
        URL.revokeObjectURL(url);
        this.exportando.set(null);
      },
      error: () => {
        this.exportando.set(null);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo generar el archivo.' });
      },
    });
  }
  /** Quien lidera o es dueño del producto también puede cargar documentación (el servidor lo valida). */
  protected readonly puedeEditarDocumentos = computed(() => {
    const usuario = this.auth.usuario();
    const producto = this.producto();
    if (this.auth.tienePermiso('productos.editar')) return true;
    return !!usuario && !!producto && [producto.lider_tecnico, producto.propietario].includes(usuario.id);
  });
  protected readonly puedeBorrarDocumentos = computed(() => this.auth.tienePermiso('productos.editar'));
  /** Los accesos los ven `ADMIN`, `PMO` y quien lidera o es dueño del producto (el servidor lo valida). */
  protected readonly puedeVerAccesos = computed(
    () => this.auth.tienePermiso('productos.accesos') || this.puedeEditarDocumentos(),
  );
  protected readonly pestanas = computed<PestanaTab[]>(() =>
    this.puedeVerAccesos() ? [...PESTANAS, { id: 'accesos', etiqueta: 'Accesos' }] : PESTANAS,
  );
  protected readonly fichas = computed(() =>
    this.pestanas().map((f) => ({ ...f, sub: SUBTITULOS[f.id] ?? '' })),
  );

  protected readonly cifras = computed(() => {
    const p = this.producto();
    if (!p) return [];
    const proyectos = p.proyectos.length;
    const clientes = p.clientes.length;
    let antiguedad = '—';
    let detalle = 'Sin fecha de puesta en producción';
    if (p.fecha_produccion) {
      const anios = Math.floor(
        (Date.now() - new Date(p.fecha_produccion).getTime()) / (365.25 * 24 * 3600 * 1000),
      );
      antiguedad = anios >= 1 ? `${anios} ${anios === 1 ? 'año' : 'años'}` : 'Menos de 1 año';
      detalle = `En producción desde ${p.fecha_produccion.split('-').reverse().join('/')}`;
    }
    return [
      { valor: p.version_actual ? `v${p.version_actual}` : '—', etiqueta: 'Versión actual' },
      { valor: antiguedad, etiqueta: detalle },
      { valor: String(proyectos), etiqueta: proyectos === 1 ? 'Proyecto' : 'Proyectos' },
      { valor: String(clientes), etiqueta: clientes === 1 ? 'Cliente atendido' : 'Clientes atendidos' },
    ];
  });

  /** Párrafos del propósito; `**texto**` se muestra en negrita. El primero es el destacado. */
  protected readonly parrafosProposito = computed(() =>
    (this.producto()?.proposito ?? '')
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
      .map((l) =>
        l
          .split('**')
          .map((t, i) => ({ t, negrita: i % 2 === 1 }))
          .filter((s) => s.t),
      ),
  );

  /**
   * El campo «stack» es texto libre. Cada línea larga se lee como párrafo (arquitectura,
   * descripción). Entre las cortas, un título («Lenguajes», «Stack», «Integraciones…» o cualquier
   * línea terminada en «:») abre un grupo y las demás líneas, separadas o no por comas, son sus
   * etiquetas. También vale «Título: a, b».
   */
  protected readonly tecnologias = computed(() => {
    const lineas = (this.producto()?.stack ?? '')
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean);
    const parrafos: string[] = [];
    const grupos: { titulo: string; items: string[] }[] = [];
    const esTitulo =
      /^(lenguajes?|stack|integraci[oó]n(es)?|frameworks?|bases? de datos|base de datos|infraestructura|herramientas|plataforma|backend|frontend|servicios|librer[ií]as|despliegue|nube|cloud)$/i;
    const nuevoGrupo = (titulo: string) => {
      const g = { titulo, items: [] as string[] };
      grupos.push(g);
      return g;
    };
    for (const linea of lineas) {
      if (linea.length > 60) {
        parrafos.push(linea);
        continue;
      }
      const conEtiqueta = /^([^:]{1,30}):\s*(.*)$/.exec(linea);
      let resto = linea;
      if (conEtiqueta) {
        nuevoGrupo(conEtiqueta[1].trim());
        resto = conEtiqueta[2];
      } else if (esTitulo.test(linea)) {
        nuevoGrupo(linea);
        continue;
      }
      const items = resto
        .split(/[,;]+/)
        .map((t) => t.trim())
        .filter(Boolean);
      (grupos[grupos.length - 1] ?? nuevoGrupo('')).items.push(...items);
    }
    return { parrafos, grupos: grupos.filter((g) => g.items.length > 0) };
  });

  protected readonly equipo = computed(() => {
    const p = this.producto();
    if (!p) return [];
    const gente: { nombre: string; rol: string; iniciales: string }[] = [];
    if (p.propietario_nombre)
      gente.push({ nombre: p.propietario_nombre, rol: 'Propietario del producto', iniciales: iniciales(p.propietario_nombre) });
    if (p.lider_tecnico_nombre)
      gente.push({ nombre: p.lider_tecnico_nombre, rol: 'Líder técnico', iniciales: iniciales(p.lider_tecnico_nombre) });
    return gente;
  });

  // --- Asociar un cliente ----------------------------------------------------
  protected readonly dialogoAbierto = signal(false);
  protected readonly guardandoCliente = signal(false);
  protected readonly opcionesClientes = signal<OpcionSelect[]>([]);
  protected readonly opcionesEstado = opciones(ETIQUETAS_ESTADO_PRODUCTO_CLIENTE);
  protected readonly clienteElegido = signal<string | null>(null);
  protected readonly clienteDesde = signal<string | null>(null);
  protected readonly clienteVersion = signal('');
  protected readonly clienteContrato = signal('');
  protected readonly clienteEstado = signal('ACTIVO');
  protected readonly clienteAlias = signal('');
  /** Id de la asociación que se está editando; `null` cuando se asocia un cliente nuevo. */
  protected readonly editandoAsociacion = signal<string | null>(null);
  protected readonly nombreAsociacion = signal('');
  protected readonly crearCliente = signal(false);
  protected readonly nuevoNombre = signal('');
  protected readonly nuevoNit = signal('');
  protected readonly nuevoSector = signal('');
  protected readonly errorDialogo = signal('');

  constructor() {
    this.cargar();
  }

  private cargar(): void {
    this.productosService.obtener(this.id).subscribe({
      next: (producto) => {
        this.producto.set(producto);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected abrirDialogo(asociacion?: ClienteProducto): void {
    this.editandoAsociacion.set(asociacion?.id ?? null);
    this.nombreAsociacion.set(asociacion?.cliente_nombre ?? '');
    this.clienteElegido.set(null);
    this.clienteAlias.set(asociacion?.alias ?? '');
    this.clienteDesde.set(asociacion?.desde ?? null);
    this.clienteVersion.set(asociacion?.version_entregada ?? this.producto()?.version_actual ?? '');
    this.clienteContrato.set(asociacion?.referencia_contrato ?? '');
    this.clienteEstado.set(asociacion?.estado ?? 'ACTIVO');
    this.crearCliente.set(false);
    this.nuevoNombre.set('');
    this.nuevoNit.set('');
    this.nuevoSector.set('');
    this.errorDialogo.set('');
    this.clientesService.listar({ page_size: 200, ordering: 'nombre' }).subscribe((r) => {
      const ya = new Set(this.producto()?.clientes.map((c) => c.cliente));
      this.opcionesClientes.set(
        r.results.filter((c) => !ya.has(c.id)).map((c) => ({ valor: c.id, etiqueta: c.nombre })),
      );
    });
    this.dialogoAbierto.set(true);
  }

  protected cerrarDialogo(): void {
    this.dialogoAbierto.set(false);
  }

  protected guardarCliente(): void {
    this.errorDialogo.set('');
    const editando = this.editandoAsociacion();
    if (editando) {
      this.guardandoCliente.set(true);
      this.clientesProductoService.actualizar(editando, this.cuerpoAsociacion()).subscribe({
        next: () => {
          this.guardandoCliente.set(false);
          this.dialogoAbierto.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: 'Cambios guardados.' });
          this.cargar();
        },
        error: (e: unknown) => this.fallo(e, 'No se pudieron guardar los cambios.'),
      });
      return;
    }
    if (this.crearCliente()) {
      if (!this.nuevoNombre().trim()) {
        this.errorDialogo.set('Escriba el nombre del cliente.');
        return;
      }
      this.guardandoCliente.set(true);
      this.clientesService
        .crear({
          nombre: this.nuevoNombre().trim(),
          nit: this.nuevoNit().trim(),
          sector: this.nuevoSector().trim(),
        })
        .subscribe({
          next: (cliente) => this.asociar(cliente.id),
          error: (e: unknown) => this.fallo(e, 'No se pudo crear el cliente.'),
        });
      return;
    }
    const elegido = this.clienteElegido();
    if (!elegido) {
      this.errorDialogo.set('Elija un cliente o cree uno nuevo.');
      return;
    }
    this.guardandoCliente.set(true);
    this.asociar(elegido);
  }

  private cuerpoAsociacion(): Partial<ClienteProducto> {
    return {
      alias: this.clienteAlias().trim(),
      desde: this.clienteDesde(),
      version_entregada: this.clienteVersion().trim(),
      referencia_contrato: this.clienteContrato().trim(),
      estado: this.clienteEstado() as never,
    };
  }

  private asociar(clienteId: string): void {
    this.clientesProductoService
      .crear({ producto: this.id, cliente: clienteId, ...this.cuerpoAsociacion() })
      .subscribe({
        next: () => {
          this.guardandoCliente.set(false);
          this.dialogoAbierto.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: 'Cliente asociado al producto.' });
          this.cargar();
        },
        error: (e: unknown) => this.fallo(e, 'No se pudo asociar el cliente.'),
      });
  }

  private fallo(error: unknown, mensajePorDefecto: string): void {
    this.guardandoCliente.set(false);
    let mensaje = mensajePorDefecto;
    if (error instanceof HttpErrorResponse) {
      const cuerpo = error.error as Partial<ErrorApi> | null;
      const detalles = cuerpo?.error?.detalles;
      mensaje = (detalles && Object.values(detalles)[0]?.[0]) ?? cuerpo?.error?.mensaje ?? mensaje;
    }
    this.errorDialogo.set(mensaje);
  }

  protected async eliminarProducto(): Promise<void> {
    const producto = this.producto();
    if (!producto) return;
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Eliminar producto',
      mensaje: `¿Eliminar «${producto.nombre}»? Dejará de aparecer en el catálogo.`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    this.productosService.eliminar(producto.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Producto eliminado.' });
        void this.router.navigate(['/productos']);
      },
      error: (error: unknown) => {
        const cuerpo = error instanceof HttpErrorResponse ? (error.error as Partial<ErrorApi> | null) : null;
        this.toast.mostrar({
          tipo: 'error',
          mensaje: cuerpo?.error?.mensaje ?? 'No se pudo eliminar el producto.',
        });
      },
    });
  }

  protected async quitarCliente(idAsociacion: string, nombre: string): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Quitar cliente',
      mensaje: `¿Quitar a «${nombre}» de este producto?`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    this.clientesProductoService.eliminar(idAsociacion).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Cliente quitado del producto.' });
        this.cargar();
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo quitar el cliente.' }),
    });
  }
}
