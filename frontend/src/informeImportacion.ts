import { mostrarInforme } from './avisos';
import type { AlertaFilaOut } from './types';

const ORDEN = { error: 0, advertencia: 1, info: 2 } as const;
const ETIQUETA = { error: 'Error', advertencia: 'Aviso', info: 'Nota' } as const;

/** Líneas legibles de las alertas de una importación: primero los errores, luego los avisos y al final las notas; dentro de cada grupo, por fila. */
export function lineasDeAlertas(alertas: AlertaFilaOut[]): string[] {
  return [...alertas]
    .sort((a, b) => ORDEN[a.nivel] - ORDEN[b.nivel] || (a.fila ?? 0) - (b.fila ?? 0))
    .map((a) => `[${ETIQUETA[a.nivel]}] ${a.fila ? `Fila ${a.fila}: ` : ''}${a.mensaje}`);
}

/** «3 errores · 800 avisos · 2 notas» y, si hay varios tipos, cuántos de cada código. */
export function resumenDeAlertas(alertas: AlertaFilaOut[]): string {
  const n = (nivel: AlertaFilaOut['nivel']) => alertas.filter((a) => a.nivel === nivel).length;
  const partes = [[n('error'), 'error(es)'], [n('advertencia'), 'aviso(s)'], [n('info'), 'nota(s)']].filter(([c]) => c).map(([c, t]) => `${c} ${t}`);
  const porCodigo = new Map<string, number>();
  alertas.forEach((a) => porCodigo.set(a.codigo, (porCodigo.get(a.codigo) ?? 0) + 1));
  const codigos = [...porCodigo].sort((a, b) => b[1] - a[1]).map(([c, k]) => `${c} ×${k}`).join(' · ');
  return `${partes.join(' · ')}.${porCodigo.size > 1 ? ` Por tipo: ${codigos}.` : ''}`;
}

export function mostrarInformeDeImportacion(nombre: string, alertas: AlertaFilaOut[]): Promise<void> {
  return mostrarInforme({ titulo: `Avisos de la importación de «${nombre}»`, resumen: resumenDeAlertas(alertas), lineas: lineasDeAlertas(alertas), archivo: 'avisos-importacion' });
}
