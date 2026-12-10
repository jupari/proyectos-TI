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
