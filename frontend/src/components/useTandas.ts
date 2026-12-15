import { useEffect, useRef, useState } from 'react';
import type { ProyectoOut } from '../types';

export const PROYECTO_GRANDE = 300;  // ítems: por encima, los módulos arrancan cerrados y las filas salen por tandas
export const PRIMERAS_FILAS = 50;
export const MAS_FILAS = 100;
const POCOS_NUEVOS = 50;

/** Hasta qué fila mostrar de cada módulo para que se vean los ítems recién agregados (quedan al final y, si no, parecería
 *  que no se crearon). Las cargas masivas no abren nada. */
export function filasParaLosNuevos(modulos: ProyectoOut['modulos'], conocidos: Set<number>): Map<number, number> {
  const nuevos = modulos.flatMap((m) => m.items.map((it, i) => ({ modulo: m.id, fila: i + 1, id: it.id }))).filter((x) => !conocidos.has(x.id));
  if (nuevos.length === 0 || nuevos.length > POCOS_NUEVOS) return new Map();
  const hasta = new Map<number, number>();
  nuevos.forEach((x) => hasta.set(x.modulo, Math.max(hasta.get(x.modulo) ?? 0, x.fila)));
  return hasta;
}

/** Estado de módulos cerrados y filas visibles. En proyectos chicos se ve todo, como siempre. */
export function useTandas(proyecto: ProyectoOut) {
  const grande = proyecto.total_items > PROYECTO_GRANDE;
  const cerradosAlAbrir = () => new Set(grande && proyecto.modulos.length > 1 ? proyecto.modulos.map((m) => m.id) : []);
  const [cerrados, setCerrados] = useState<Set<number>>(cerradosAlAbrir);
  const [limites, setLimites] = useState<Map<number, number>>(new Map());
  const conocidos = useRef<{ proyecto: number; items: Set<number> } | null>(null);

  useEffect(() => {
    const antes = conocidos.current;
    conocidos.current = { proyecto: proyecto.id, items: new Set(proyecto.modulos.flatMap((m) => m.items.map((i) => i.id))) };
    if (!antes) return;
    if (antes.proyecto !== proyecto.id) { setCerrados(cerradosAlAbrir()); setLimites(new Map()); return; }
    const hasta = filasParaLosNuevos(proyecto.modulos, antes.items);
    if (hasta.size === 0) return;
    setCerrados((c) => new Set([...c].filter((id) => !hasta.has(id))));
    setLimites((l) => new Map([...l, ...[...hasta].map(([id, n]) => [id, Math.max(n, l.get(id) ?? PRIMERAS_FILAS)] as const)]));
  }, [proyecto.id, proyecto.modulos]); // eslint-disable-line react-hooks/exhaustive-deps

  const limiteDe = (moduloId: number) => (grande ? limites.get(moduloId) ?? PRIMERAS_FILAS : Infinity);
  const mostrarMas = (moduloId: number) => setLimites((l) => new Map(l).set(moduloId, (l.get(moduloId) ?? PRIMERAS_FILAS) + MAS_FILAS));
  return { cerrados, setCerrados, limiteDe, mostrarMas };
}
