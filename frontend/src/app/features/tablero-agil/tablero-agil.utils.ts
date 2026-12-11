import { ETIQUETAS_ESTADO_TAREA, EstadoTarea } from '../../core/models';
import { Tarjeta } from './data/tablero-agil.model';

/** Interpreta el tiempo al estilo Jira: «2h 30m», «1d», «1d 4h», «90m», «1.5h» o «1,5».
 * Un número solo se toma como horas. `horasPorDia` es la jornada del tablero (8 por defecto).
 * Devuelve las horas en decimal, o `null` si el texto no se entiende o no es positivo. */
export function parsearDuracion(texto: string, horasPorDia = 8): number | null {
  const limpio = texto.trim().toLowerCase().replace(/,/g, '.');
  if (!limpio) return null;
  if (/^\d+(\.\d+)?$/.test(limpio)) return Number(limpio) > 0 ? redondear(Number(limpio)) : null;

  const partes = limpio.match(/\d+(?:\.\d+)?\s*[dhm]/g);
  if (!partes || partes.join('').replace(/\s/g, '') !== limpio.replace(/\s/g, '')) return null;

  let horas = 0;
  for (const parte of partes) {
    const valor = Number(parte.slice(0, -1));
    const unidad = parte.slice(-1);
    if (unidad === 'd') horas += valor * horasPorDia;
    else if (unidad === 'h') horas += valor;
    else horas += valor / 60;
  }
  return horas > 0 ? redondear(horas) : null;
}

/** Horas decimales como «2h 30m». */
export function formatearDuracion(horas: number): string {
  if (!horas) return '0h';
  const minutos = Math.round(horas * 60);
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  if (h && m) return `${h}h ${m}m`;
  return h ? `${h}h` : `${m}m`;
}

function redondear(valor: number): number {
  return Math.round(valor * 100) / 100;
}

/** Porcentaje (0–100) de horas ejecutadas sobre las estimadas, para la barra de la tarjeta. */
export function porcentajeHoras(tarjeta: Pick<Tarjeta, 'horas_ejecutadas' | 'horas_estimadas'>): number {
  const estimadas = Number(tarjeta.horas_estimadas);
  if (!estimadas) return 0;
  return Math.min(100, Math.round((Number(tarjeta.horas_ejecutadas) / estimadas) * 100));
}

export function excedeEstimacion(tarjeta: Pick<Tarjeta, 'horas_ejecutadas' | 'horas_estimadas'>): boolean {
  return Number(tarjeta.horas_estimadas) > 0 && Number(tarjeta.horas_ejecutadas) > Number(tarjeta.horas_estimadas);
}

/** Iniciales para el avatar del responsable («Ana Pérez» → «AP»). */
export function iniciales(nombre: string | null): string {
  if (!nombre) return '—';
  const palabras = nombre.trim().split(/\s+/).filter(Boolean);
  return ((palabras[0]?.[0] ?? '') + (palabras.length > 1 ? (palabras[palabras.length - 1][0] ?? '') : '')).toUpperCase();
}

/** Mueve `tarjeta` a `columnaDestino` en una copia del tablero (actualización optimista). */
export function moverEnColumnas<C extends { id: string; tarjetas: Tarjeta[]; total: number }>(
  columnas: C[],
  tarjetaId: string,
  columnaDestino: string,
  estadoDestino: Tarjeta['estado'],
  posicion?: number | null,
): C[] {
  let movida: Tarjeta | undefined;
  const sinTarjeta = columnas.map((c) => {
    const resto = c.tarjetas.filter((t) => {
      if (t.id === tarjetaId) {
        movida = t;
        return false;
      }
      return true;
    });
    return { ...c, tarjetas: resto, total: resto.length };
  });
  if (!movida) return columnas;
  const tarjeta = { ...movida, estado: estadoDestino };
  return sinTarjeta.map((c) => {
    if (c.id !== columnaDestino) return c;
    const tarjetas = [...c.tarjetas];
    const indice = posicion == null ? tarjetas.length : Math.max(0, Math.min(posicion, tarjetas.length));
    tarjetas.splice(indice, 0, tarjeta);
    return { ...c, tarjetas, total: tarjetas.length };
  });
}

/** Mensaje legible de un error de la API: `detail`, o el primer error de un campo. */
export function mensajeDeError(respuesta: unknown, porDefecto: string): string {
  const cuerpo = (respuesta as { error?: unknown } | null)?.error;
  if (typeof cuerpo === 'string' && cuerpo) return cuerpo;
  if (cuerpo && typeof cuerpo === 'object') {
    const registro = cuerpo as Record<string, unknown>;
    if (typeof registro['detail'] === 'string') return registro['detail'];
    for (const valor of Object.values(registro)) {
      const primero = Array.isArray(valor) ? valor[0] : valor;
      if (typeof primero === 'string' && primero) return primero;
    }
  }
  return porDefecto;
}

/** Fecha y hora cortas para el hilo de actividad («3 mar, 14:05»). */
export function formatoFechaHora(iso: string): string {
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return '';
  return fecha.toLocaleString('es-CO', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

/** Una lista de tarjetas del backlog: un sprint (`id`) o el propio backlog (`id = null`). */
export interface ListaBacklog {
  id: string | null;
  tareas: Tarjeta[];
}

/** Mueve la tarjeta `tareaId` a la lista `destino` en la posición `posicion` (al final si es
 * `null`), en una copia. Si la tarjeta no está en ninguna lista devuelve las mismas listas. */
export function moverEntreListas(
  listas: ListaBacklog[],
  tareaId: string,
  destino: string | null,
  posicion: number | null = null,
): ListaBacklog[] {
  let movida: Tarjeta | undefined;
  const sin = listas.map((l) => ({
    ...l,
    tareas: l.tareas.filter((t) => {
      if (t.id === tareaId) {
        movida = t;
        return false;
      }
      return true;
    }),
  }));
  if (!movida) return listas;
  const tarjeta = movida;
  return sin.map((l) => {
    if (l.id !== destino) return l;
    const tareas = [...l.tareas];
    const indice = posicion === null ? tareas.length : Math.max(0, Math.min(posicion, tareas.length));
    tareas.splice(indice, 0, tarjeta);
    return { ...l, tareas };
  });
}

/** Días que le quedan al sprint hasta `fin` (0 si ya pasó); `null` sin fecha. */
export function diasRestantes(fin: string | null, hoy: string): number | null {
  if (!fin) return null;
  const [a, m, d] = fin.split('-').map(Number);
  const [ha, hm, hd] = hoy.split('-').map(Number);
  const dias = Math.round((new Date(a, m - 1, d).getTime() - new Date(ha, hm - 1, hd).getTime()) / 86_400_000);
  return Math.max(0, dias);
}

/** Estados que el tablero debe tener siempre en alguna columna (igual que el servidor). */
export const ESTADOS_OBLIGATORIOS: EstadoTarea[] = ['PENDIENTE', 'EN_PROGRESO', 'COMPLETADA'];

/** Una columna mientras se edita; `clave` solo sirve para que la lista no se repinte al reordenar. */
export interface ColumnaEdicion {
  clave: number;
  id: string | null;
  nombre: string;
  estado: EstadoTarea;
  limite_wip: number | null;
}

/** Revisa las columnas antes de guardar con las mismas reglas del servidor. Devuelve el primer
 * problema en lenguaje claro, o `null` si todo está bien. */
export function validarColumnas(columnas: ColumnaEdicion[]): string | null {
  if (columnas.length === 0) return 'El tablero necesita al menos una columna.';
  const nombres = columnas.map((c) => c.nombre.trim().toLowerCase());
  if (nombres.some((n) => !n)) return 'Todas las columnas necesitan un nombre.';
  if (new Set(nombres).size !== nombres.length) return 'Los nombres de las columnas no pueden repetirse.';
  if (columnas.some((c) => c.limite_wip !== null && (!Number.isInteger(c.limite_wip) || c.limite_wip < 1))) {
    return 'El límite de tareas en curso debe ser un número entero de 1 o más.';
  }
  const faltan = ESTADOS_OBLIGATORIOS.filter((e) => !columnas.some((c) => c.estado === e));
  if (faltan.length > 0) {
    return `Debe haber al menos una columna para: ${faltan.map((e) => ETIQUETAS_ESTADO_TAREA[e]).join(', ')}.`;
  }
  return null;
}

/** Sube (`delta` = -1) o baja (`delta` = 1) una columna sin mutar la lista original. */
export function moverColumna(columnas: ColumnaEdicion[], indice: number, delta: number): ColumnaEdicion[] {
  const destino = indice + delta;
  if (indice < 0 || indice >= columnas.length || destino < 0 || destino >= columnas.length) return columnas;
  const copia = [...columnas];
  [copia[indice], copia[destino]] = [copia[destino], copia[indice]];
  return copia;
}

/** Segundos como reloj: «0:05:07» o «1:30:00». Un valor negativo o inválido se toma como cero. */
export function formatoReloj(segundos: number): string {
  const total = Math.max(Math.floor(Number.isFinite(segundos) ? segundos : 0), 0);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}
