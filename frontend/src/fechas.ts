/** Meses cumplidos desde una fecha «AAAA-MM-DD». */
export function meses(fecha: string): number {
  const [a, m, d] = fecha.split('-').map(Number);
  const h = new Date();
  return (h.getFullYear() - a) * 12 + (h.getMonth() + 1 - m) - (h.getDate() < d ? 1 : 0);
}
