import { ModeloBase } from './comun.model';

export type TipoProducto =
  | 'APLICACION_WEB'
  | 'API'
  | 'MOVIL'
  | 'INTEGRACION'
  | 'DATOS'
  | 'INFRAESTRUCTURA'
  | 'OTRO';

export type CicloVidaProducto = 'EN_DESARROLLO' | 'PRODUCCION' | 'SOPORTE' | 'DEPRECADO' | 'RETIRADO';

export type CriticidadProducto = 'ALTA' | 'MEDIA' | 'BAJA';

export type EstadoProductoCliente = 'ACTIVO' | 'SUSPENDIDO' | 'FINALIZADO';

export const ETIQUETAS_TIPO_PRODUCTO: Record<TipoProducto, string> = {
  APLICACION_WEB: 'Aplicación web',
  API: 'API o servicio',
  MOVIL: 'Aplicación móvil',
  INTEGRACION: 'Integración',
  DATOS: 'Datos o analítica',
  INFRAESTRUCTURA: 'Infraestructura',
  OTRO: 'Otro',
};

export const ETIQUETAS_CICLO_VIDA_PRODUCTO: Record<CicloVidaProducto, string> = {
  EN_DESARROLLO: 'En desarrollo',
  PRODUCCION: 'En producción',
  SOPORTE: 'En soporte',
  DEPRECADO: 'Deprecado',
  RETIRADO: 'Retirado',
};

export const ETIQUETAS_CRITICIDAD_PRODUCTO: Record<CriticidadProducto, string> = {
  ALTA: 'Alta',
  MEDIA: 'Media',
  BAJA: 'Baja',
};

export const ETIQUETAS_ESTADO_PRODUCTO_CLIENTE: Record<EstadoProductoCliente, string> = {
  ACTIVO: 'Activo',
  SUSPENDIDO: 'Suspendido',
  FINALIZADO: 'Finalizado',
};

export interface ClienteProducto extends ModeloBase {
  producto: string;
  cliente: string;
  cliente_nombre: string;
  /** Cómo llama este cliente a la aplicación; el producto es el mismo. */
  alias: string;
  desde: string | null;
  version_entregada: string;
  referencia_contrato: string;
  estado: EstadoProductoCliente;
  notas: string;
}

export interface ProyectoDeProducto {
  id: string;
  codigo: string;
  nombre: string;
  estado: string;
}

/** Beneficio clave de la vitrina del producto (máximo 3). */
export interface BeneficioProducto {
  titulo: string;
  texto: string;
}

export interface Producto extends ModeloBase {
  codigo: string;
  nombre: string;
  descripcion: string;
  proposito: string;
  tipo: TipoProducto;
  ciclo_vida: CicloVidaProducto;
  criticidad: CriticidadProducto;
  area: string | null;
  area_nombre: string | null;
  propietario: string | null;
  propietario_nombre: string | null;
  propietario_correo: string | null;
  lider_tecnico: string | null;
  lider_tecnico_nombre: string | null;
  version_actual: string;
  fecha_produccion: string | null;
  stack: string;
  sla: string;
  captura_url: string;
  beneficios: BeneficioProducto[];
  proyectos: ProyectoDeProducto[];
  clientes: ClienteProducto[];
}

/** Cuerpo de escritura: sin `codigo` (lo genera el servidor). */
export interface ProductoEscritura {
  nombre: string;
  descripcion: string;
  proposito: string;
  tipo: string;
  ciclo_vida: string;
  criticidad: string;
  area: string | null;
  propietario: string | null;
  lider_tecnico: string | null;
  version_actual: string;
  fecha_produccion: string | null;
  stack: string;
  sla: string;
  captura_url: string;
  beneficios: BeneficioProducto[];
}

/** Un producto que usa el cliente, con el alias con el que lo conoce. */
export interface ProductoDeCliente {
  /** Id de la asociación (`ClienteProducto`). */
  id: string;
  producto: string;
  producto_codigo: string;
  producto_nombre: string;
  alias: string;
  estado: EstadoProductoCliente;
}

export interface Cliente extends ModeloBase {
  nombre: string;
  nit: string;
  sector: string;
  contacto_nombre: string;
  contacto_correo: string;
  contacto_telefono: string;
  productos: ProductoDeCliente[];
}

/** `GET /productos/{id}/historia-horas/`: horas aprobadas de todos los proyectos del producto.
 * Los valores en dinero vienen en `null` para quien no es ADMIN ni PMO. */
export interface HistoriaHoras {
  producto: { id: string; codigo: string; nombre: string; fecha_produccion: string | null };
  puede_ver_costos: boolean;
  resumen: {
    horas_planeadas: number;
    horas_ejecutadas: number;
    horas_construccion: number;
    horas_posproduccion: number;
    pct_horas: number | null;
    costo_ejecutado: number | null;
    costo_construccion: number | null;
    primer_mes: string | null;
    ultimo_mes: string | null;
  };
  por_mes: { mes: string; construccion: number; posproduccion: number; total: number }[];
  por_proyecto: {
    id: string;
    codigo: string;
    nombre: string;
    estado: string;
    horas_planeadas: number;
    horas_ejecutadas: number;
    pct_horas: number | null;
    costo: number | null;
  }[];
  por_recurso: { id: string; nombre: string; perfil: string; horas: number; costo: number | null }[];
  por_perfil: { perfil: string; horas: number; costo: number | null }[];
}

export type NivelDocumento = 'obligatorio' | 'recomendado' | 'opcional';

export interface DocumentoProducto {
  id: string;
  titulo: string;
  descripcion: string;
  enlace: string;
  tiene_archivo: boolean;
  nombre_original: string;
  tamano_bytes: number;
  version: number;
  revisado_en: string | null;
  revisado_por_nombre: string | null;
  /** Sin revisar en más de un año. */
  desactualizado: boolean;
  creado_en: string;
}

export interface TipoDocumentacion {
  tipo: string;
  etiqueta: string;
  nivel: NivelDocumento;
  tiene_plantilla: boolean;
  cumplido: boolean;
  documentos: DocumentoProducto[];
}

/** `GET /productos/{id}/documentacion/`: la lista de verificación de la hoja de vida. */
export interface Documentacion {
  tipos: TipoDocumentacion[];
  completitud: {
    obligatorios_total: number;
    obligatorios_cumplidos: number;
    porcentaje: number;
    faltantes: string[];
    desactualizados: number;
  };
}

export const ETIQUETAS_PROVEEDOR_REPOSITORIO: Record<string, string> = {
  GITHUB: 'GitHub',
  GITLAB: 'GitLab',
  AZURE_DEVOPS: 'Azure DevOps',
  BITBUCKET: 'Bitbucket',
  OTRO: 'Otro',
};

export const ETIQUETAS_ROL_REPOSITORIO: Record<string, string> = {
  BACKEND: 'Backend',
  FRONTEND: 'Frontend',
  MOVIL: 'Móvil',
  INFRAESTRUCTURA: 'Infraestructura como código',
  DOCUMENTACION: 'Documentación',
  OTRO: 'Otro',
};

export const ETIQUETAS_AMBIENTE_INSTALACION: Record<string, string> = {
  DESARROLLO: 'Desarrollo',
  PRUEBAS: 'Pruebas',
  PRODUCCION: 'Producción',
  RECUPERACION: 'Recuperación',
};

export const ETIQUETAS_ALOJAMIENTO_INSTALACION: Record<string, string> = {
  PROPIA: 'Infraestructura propia',
  CLIENTE: 'Infraestructura del cliente',
  NUBE: 'Nube',
};

export interface Repositorio extends ModeloBase {
  producto: string;
  nombre: string;
  proveedor: string;
  proveedor_etiqueta: string;
  rol: string;
  rol_etiqueta: string;
  url: string;
  rama_produccion: string;
  url_ci: string;
  notas: string;
}

export interface VersionProducto extends ModeloBase {
  producto: string;
  version: string;
  fecha: string;
  notas: string;
  proyecto: string | null;
  proyecto_codigo: string | null;
}

export interface Instalacion extends ModeloBase {
  producto: string;
  ambiente: string;
  ambiente_etiqueta: string;
  alojamiento: string;
  alojamiento_etiqueta: string;
  cliente: string | null;
  cliente_nombre: string | null;
  proveedor: string;
  region: string;
  url: string;
  host: string;
  version_desplegada: string;
  fecha_ultimo_despliegue: string | null;
  metodo_despliegue: string;
  responsable: string | null;
  responsable_nombre: string | null;
  acceso_como_llegar: string;
  notas: string;
}

export interface ContactoProducto extends ModeloBase {
  producto: string;
  rol: string;
  nombre: string;
  correo: string;
  telefono: string;
  canal: string;
  orden: number;
}

export const ETIQUETAS_TIPO_ACCESO: Record<string, string> = {
  SERVIDOR: 'Servidor',
  BASE_DATOS: 'Base de datos',
  PANEL: 'Panel de administración',
  API: 'API o servicio externo',
  CUENTA_SERVICIO: 'Cuenta de servicio',
  REPOSITORIO: 'Repositorio o registro de imágenes',
  OTRO: 'Otro',
};

export type AlertaAcceso = 'vencido' | 'por_vencer' | 'sin_rotar' | 'sin_responsable';

export const ETIQUETAS_ALERTA_ACCESO: Record<AlertaAcceso, string> = {
  vencido: 'Vencido',
  por_vencer: 'Vence pronto',
  sin_rotar: 'Sin rotar',
  sin_responsable: 'Sin responsable',
};

/** Un acceso: qué es, con qué usuario y dónde vive la clave. **No tiene campo de clave.** */
export interface Acceso extends ModeloBase {
  producto: string;
  instalacion: string;
  instalacion_etiqueta: string;
  tipo: string;
  tipo_etiqueta: string;
  descripcion: string;
  usuario: string;
  donde_vive_la_clave: string;
  responsable: string | null;
  responsable_nombre: string | null;
  ultima_rotacion: string | null;
  vence_en: string | null;
  alertas: AlertaAcceso[];
}

export interface ResumenAlertasAccesos {
  total: number;
  por_alerta: Partial<Record<AlertaAcceso, number>>;
  productos: { id: string; codigo: string; nombre: string; accesos: number }[];
}

/** `GET /productos/resumen/`: cifras de las hojas de vida. */
export interface ResumenProductos {
  en_operacion: number;
  documentacion_incompleta: number;
  proyectos_sin_producto: number;
}

/** Un proyecto que ya vive en producción o soporte y aún no tiene producto. */
export interface CandidatoProducto {
  id: string;
  codigo: string;
  nombre: string;
  estado: string;
  gerente_nombre: string | null;
}

export interface ResultadoCreacionProductos {
  creados: { proyecto: string; producto: string }[];
  omitidos: { proyecto: string; motivo: string }[];
}
