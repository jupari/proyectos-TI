import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';

import {
  ClienteProducto,
  ErrorApi,
  ETIQUETAS_ALOJAMIENTO_INSTALACION,
  ETIQUETAS_AMBIENTE_INSTALACION,
  ETIQUETAS_PROVEEDOR_REPOSITORIO,
  ETIQUETAS_ROL_REPOSITORIO,
  ProyectoDeProducto,
  RespuestaPaginada,
} from '../../../../core/models';
import { ConfirmacionService } from '../../../../core/ui/confirmacion.service';
import { ToastService } from '../../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { Boton } from '../../../../shared/ui/boton/boton';
import { Card } from '../../../../shared/ui/card/card';
import { Datepicker } from '../../../../shared/ui/datepicker/datepicker';
import { EstadoVacio } from '../../../../shared/ui/estado-vacio/estado-vacio';
import { Input } from '../../../../shared/ui/input/input';
import { Modal } from '../../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../../shared/ui/select/select';
import { Textarea } from '../../../../shared/ui/textarea/textarea';
import { UsuariosService } from '../../../admin/data/usuarios.service';
import {
  ContactosProductoService,
  InstalacionesService,
  RepositoriosService,
  VersionesProductoService,
} from '../../data/productos.service';

type TipoCampo = 'texto' | 'url' | 'correo' | 'fecha' | 'seleccion' | 'area';
type Fila = Record<string, unknown> & { id: string };

interface CampoForm {
  clave: string;
  etiqueta: string;
  tipo: TipoCampo;
  requerido?: boolean;
  ayuda?: string;
  placeholder?: string;
  opciones?: OpcionSelect[] | 'clientes' | 'proyectos' | 'usuarios';
}

interface ColumnaSeccion {
  titulo: string;
  texto: (fila: Fila) => string;
  /** Si devuelve una dirección, la celda es un enlace que abre en otra pestaña. */
  enlace?: (fila: Fila) => string | null;
  esFecha?: boolean;
}

interface ServicioHijo {
  listar(parametros?: Record<string, string | number | boolean | undefined | null>): Observable<RespuestaPaginada<Fila>>;
  crear(cuerpo: Partial<Fila>): Observable<unknown>;
  actualizar(id: string, cuerpo: Partial<Fila>): Observable<unknown>;
  eliminar(id: string): Observable<void>;
}

interface SeccionOperacion {
  id: string;
  titulo: string;
  singular: string;
  vacio: string;
  aviso?: string;
  servicio: ServicioHijo;
  campos: CampoForm[];
  columnas: ColumnaSeccion[];
}

function opciones(etiquetas: Record<string, string>): OpcionSelect[] {
  return Object.entries(etiquetas).map(([valor, etiqueta]) => ({ valor, etiqueta }));
}

const texto = (clave: string) => (fila: Fila) => String(fila[clave] ?? '') || '—';

/** Operación del producto: dónde está el código, qué versiones se publicaron, dónde está instalado
 * (incluida la infraestructura de un cliente) y a quién acudir. No guarda claves: los accesos se
 * registran aparte, solo con dónde vive cada clave. */
@Component({
  selector: 'app-operacion-producto',
  templateUrl: './operacion.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    Boton,
    Card,
    Datepicker,
    EstadoVacio,
    Input,
    Modal,
    Select,
    Textarea,
    FechaCortaPipe,
  ],
})
export class OperacionProducto implements OnInit {
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);
  private readonly usuariosService = inject(UsuariosService);

  private readonly repositorios = inject(RepositoriosService) as unknown as ServicioHijo;
  private readonly versiones = inject(VersionesProductoService) as unknown as ServicioHijo;
  private readonly instalaciones = inject(InstalacionesService) as unknown as ServicioHijo;
  private readonly contactos = inject(ContactosProductoService) as unknown as ServicioHijo;

  readonly productoId = input.required<string>();
  readonly proyectos = input<ProyectoDeProducto[]>([]);
  readonly clientes = input<ClienteProducto[]>([]);
  readonly puedeEditar = input(false);
  readonly puedeBorrar = input(false);

  private readonly usuarios = signal<OpcionSelect[]>([]);

  protected readonly secciones: SeccionOperacion[] = [
    {
      id: 'repositorios',
      titulo: 'Repositorios de código',
      singular: 'repositorio',
      vacio: 'Aún no se ha registrado dónde está el código.',
      aviso: 'La dirección no debe llevar usuario ni clave.',
      servicio: this.repositorios,
      campos: [
        { clave: 'nombre', etiqueta: 'Nombre', tipo: 'texto', requerido: true, placeholder: 'api-portal' },
        { clave: 'proveedor', etiqueta: 'Proveedor', tipo: 'seleccion', requerido: true, opciones: opciones(ETIQUETAS_PROVEEDOR_REPOSITORIO) },
        { clave: 'rol', etiqueta: 'Contiene', tipo: 'seleccion', requerido: true, opciones: opciones(ETIQUETAS_ROL_REPOSITORIO) },
        { clave: 'url', etiqueta: 'Dirección', tipo: 'url', requerido: true, placeholder: 'https://github.com/…' },
        { clave: 'rama_produccion', etiqueta: 'Rama de producción', tipo: 'texto', placeholder: 'main' },
        { clave: 'url_ci', etiqueta: 'Dirección del CI/CD', tipo: 'url', ayuda: 'Pipeline o acciones que despliegan.' },
        { clave: 'notas', etiqueta: 'Notas', tipo: 'area' },
      ],
      columnas: [
        { titulo: 'Repositorio', texto: texto('nombre'), enlace: (f) => String(f['url'] ?? '') || null },
        { titulo: 'Proveedor', texto: texto('proveedor_etiqueta') },
        { titulo: 'Contiene', texto: texto('rol_etiqueta') },
        { titulo: 'Rama', texto: texto('rama_produccion') },
        { titulo: 'CI/CD', texto: (f) => (f['url_ci'] ? 'Abrir' : '—'), enlace: (f) => String(f['url_ci'] ?? '') || null },
      ],
    },
    {
      id: 'versiones',
      titulo: 'Versiones publicadas',
      singular: 'versión',
      vacio: 'Todavía no se ha registrado ninguna versión.',
      servicio: this.versiones,
      campos: [
        { clave: 'version', etiqueta: 'Versión', tipo: 'texto', requerido: true, placeholder: '1.2.0' },
        { clave: 'fecha', etiqueta: 'Fecha de publicación', tipo: 'fecha', requerido: true },
        { clave: 'proyecto', etiqueta: 'Proyecto que la produjo', tipo: 'seleccion', opciones: 'proyectos' },
        { clave: 'notas', etiqueta: 'Qué cambió', tipo: 'area' },
      ],
      columnas: [
        { titulo: 'Versión', texto: texto('version') },
        { titulo: 'Fecha', texto: texto('fecha'), esFecha: true },
        { titulo: 'Proyecto', texto: texto('proyecto_codigo') },
        { titulo: 'Notas', texto: texto('notas') },
      ],
    },
    {
      id: 'instalaciones',
      titulo: 'Dónde está instalado',
      singular: 'instalación',
      vacio: 'Aún no se ha registrado dónde corre el producto.',
      aviso: 'No escriba claves. Cómo se llega al servidor sí: VPN, servidor de salto, ventanas.',
      servicio: this.instalaciones,
      campos: [
        { clave: 'ambiente', etiqueta: 'Ambiente', tipo: 'seleccion', requerido: true, opciones: opciones(ETIQUETAS_AMBIENTE_INSTALACION) },
        { clave: 'alojamiento', etiqueta: 'Alojamiento', tipo: 'seleccion', requerido: true, opciones: opciones(ETIQUETAS_ALOJAMIENTO_INSTALACION) },
        { clave: 'cliente', etiqueta: 'Cliente', tipo: 'seleccion', opciones: 'clientes', ayuda: 'Obligatorio si está en infraestructura del cliente.' },
        { clave: 'proveedor', etiqueta: 'Proveedor o nube', tipo: 'texto', placeholder: 'Render, Azure, AWS…' },
        { clave: 'region', etiqueta: 'Región', tipo: 'texto' },
        { clave: 'url', etiqueta: 'Dirección', tipo: 'url', placeholder: 'https://…' },
        { clave: 'host', etiqueta: 'Servidor (host)', tipo: 'texto' },
        { clave: 'version_desplegada', etiqueta: 'Versión desplegada', tipo: 'texto' },
        { clave: 'fecha_ultimo_despliegue', etiqueta: 'Último despliegue', tipo: 'fecha' },
        { clave: 'metodo_despliegue', etiqueta: 'Cómo se despliega', tipo: 'texto', placeholder: 'CI/CD, manual…' },
        { clave: 'responsable', etiqueta: 'Responsable', tipo: 'seleccion', opciones: 'usuarios' },
        { clave: 'acceso_como_llegar', etiqueta: 'Cómo se llega', tipo: 'area' },
        { clave: 'notas', etiqueta: 'Notas', tipo: 'area' },
      ],
      columnas: [
        { titulo: 'Ambiente', texto: texto('ambiente_etiqueta') },
        { titulo: 'Alojamiento', texto: (f) => `${f['alojamiento_etiqueta'] ?? ''}${f['cliente_nombre'] ? ` · ${f['cliente_nombre']}` : ''}` },
        { titulo: 'Dirección', texto: texto('url'), enlace: (f) => String(f['url'] ?? '') || null },
        { titulo: 'Versión', texto: texto('version_desplegada') },
        { titulo: 'Último despliegue', texto: texto('fecha_ultimo_despliegue'), esFecha: true },
        { titulo: 'Responsable', texto: texto('responsable_nombre') },
      ],
    },
    {
      id: 'contactos',
      titulo: 'Soporte y escalamiento',
      singular: 'contacto',
      vacio: 'Aún no hay a quién acudir. Registre al menos al soporte y al responsable.',
      aviso: 'Solo contactos de trabajo.',
      servicio: this.contactos,
      campos: [
        { clave: 'rol', etiqueta: 'Rol', tipo: 'texto', requerido: true, placeholder: 'Soporte primer nivel' },
        { clave: 'nombre', etiqueta: 'Nombre', tipo: 'texto', requerido: true },
        { clave: 'correo', etiqueta: 'Correo', tipo: 'correo' },
        { clave: 'telefono', etiqueta: 'Teléfono', tipo: 'texto' },
        { clave: 'canal', etiqueta: 'Canal', tipo: 'texto', placeholder: 'Teams, mesa de ayuda…' },
        { clave: 'orden', etiqueta: 'Orden de escalamiento', tipo: 'texto', ayuda: '1 es a quien se acude primero.' },
      ],
      columnas: [
        { titulo: 'Orden', texto: texto('orden') },
        { titulo: 'Rol', texto: texto('rol') },
        { titulo: 'Nombre', texto: texto('nombre') },
        { titulo: 'Correo', texto: texto('correo') },
        { titulo: 'Teléfono', texto: texto('telefono') },
        { titulo: 'Canal', texto: texto('canal') },
      ],
    },
  ];

  protected readonly cargando = signal(true);
  protected readonly filas = signal<Record<string, Fila[]>>({});

  // --- Formulario (uno solo para las cuatro secciones) ----------------------------
  protected readonly seccionActiva = signal<SeccionOperacion | null>(null);
  protected readonly editandoId = signal<string | null>(null);
  protected readonly valores = signal<Record<string, string>>({});
  protected readonly guardando = signal(false);
  protected readonly errorDialogo = signal('');

  ngOnInit(): void {
    this.usuariosService
      .listar({ page_size: 200, ordering: 'nombres' })
      .subscribe((r) =>
        this.usuarios.set(
          r.results.map((u) => ({ valor: u.id, etiqueta: `${u.nombres} ${u.apellidos}` })),
        ),
      );
    this.cargarTodo();
  }

  private cargarTodo(): void {
    for (const seccion of this.secciones) this.cargarSeccion(seccion);
  }

  private cargarSeccion(seccion: SeccionOperacion): void {
    seccion.servicio
      .listar({ producto: this.productoId(), page_size: 200 })
      .subscribe({
        next: (r) => {
          this.filas.update((actual) => ({ ...actual, [seccion.id]: r.results }));
          this.cargando.set(false);
        },
        error: () => {
          this.cargando.set(false);
          this.toast.mostrar({ tipo: 'error', mensaje: `No se pudo cargar: ${seccion.titulo}.` });
        },
      });
  }

  protected filasDe(seccion: SeccionOperacion): Fila[] {
    return this.filas()[seccion.id] ?? [];
  }

  protected opcionesDe(campo: CampoForm): OpcionSelect[] {
    if (Array.isArray(campo.opciones)) return campo.opciones;
    if (campo.opciones === 'clientes') {
      return this.clientes().map((c) => ({ valor: c.cliente, etiqueta: c.cliente_nombre }));
    }
    if (campo.opciones === 'proyectos') {
      return this.proyectos().map((p) => ({ valor: p.id, etiqueta: `${p.codigo} — ${p.nombre}` }));
    }
    return this.usuarios();
  }

  // --- Alta y edición ----------------------------------------------------------------
  protected abrir(seccion: SeccionOperacion, fila?: Fila): void {
    const valores: Record<string, string> = {};
    for (const campo of seccion.campos) {
      const actual = fila?.[campo.clave];
      valores[campo.clave] = actual === null || actual === undefined ? '' : String(actual);
    }
    this.valores.set(valores);
    this.editandoId.set(fila?.id ?? null);
    this.errorDialogo.set('');
    this.seccionActiva.set(seccion);
  }

  protected cerrar(): void {
    this.seccionActiva.set(null);
  }

  protected cambiar(clave: string, valor: unknown): void {
    this.valores.update((v) => ({ ...v, [clave]: valor === null || valor === undefined ? '' : String(valor) }));
  }

  protected guardar(): void {
    const seccion = this.seccionActiva();
    if (!seccion) return;
    const valores = this.valores();
    for (const campo of seccion.campos) {
      if (campo.requerido && !valores[campo.clave]?.trim()) {
        this.errorDialogo.set(`Complete: ${campo.etiqueta}.`);
        return;
      }
    }

    const cuerpo: Record<string, unknown> = { producto: this.productoId() };
    for (const campo of seccion.campos) {
      const valor = valores[campo.clave]?.trim() ?? '';
      if (campo.tipo === 'fecha' || campo.tipo === 'seleccion') cuerpo[campo.clave] = valor || null;
      else if (campo.clave === 'orden') cuerpo[campo.clave] = valor ? Number(valor) : 0;
      else cuerpo[campo.clave] = valor;
    }

    this.guardando.set(true);
    const id = this.editandoId();
    const peticion = id
      ? seccion.servicio.actualizar(id, cuerpo as Partial<Fila>)
      : seccion.servicio.crear(cuerpo as Partial<Fila>);
    peticion.subscribe({
      next: () => {
        this.guardando.set(false);
        this.seccionActiva.set(null);
        this.toast.mostrar({ tipo: 'exito', mensaje: id ? 'Cambios guardados.' : 'Registro agregado.' });
        this.cargarSeccion(seccion);
      },
      error: (e: unknown) => {
        this.guardando.set(false);
        this.errorDialogo.set(this.mensajeDe(e));
      },
    });
  }

  private mensajeDe(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const cuerpo = error.error as Partial<ErrorApi> | null;
      const detalles = cuerpo?.error?.detalles;
      return (
        (detalles && Object.values(detalles)[0]?.[0]) ??
        cuerpo?.error?.mensaje ??
        'No se pudo guardar.'
      );
    }
    return 'No se pudo guardar.';
  }

  protected async quitar(seccion: SeccionOperacion, fila: Fila): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: `Quitar ${seccion.singular}`,
      mensaje: `¿Quitar este ${seccion.singular} de la hoja de vida?`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    seccion.servicio.eliminar(fila.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Registro quitado.' });
        this.cargarSeccion(seccion);
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo quitar.' }),
    });
  }
}
