/** La fecha de hoy «AAAA-MM-DD» en la hora local (toISOString daría la de UTC). */
export function hoy(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Meses cumplidos desde una fecha «AAAA-MM-DD». */
export function meses(fecha: string): number {
  const [a, m, d] = fecha.split('-').map(Number);
  const h = new Date();
  return (h.getFullYear() - a) * 12 + (h.getMonth() + 1 - m) - (h.getDate() < d ? 1 : 0);
}
