/** Sugiere recursos que quizá son el mismo escrito distinto. Solo sugiere: la persona decide qué unificar. */
const normal = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  .replace(/[^a-z0-9]+/g, ' ').trim().split(' ').map((p) => p.replace(/(?<=..)s$/, '')).join(' ');

const pares = (t: string) => new Set(Array.from({ length: Math.max(t.length - 1, 0) }, (_, i) => t.slice(i, i + 2)));

export function seParecen(a: string, b: string): boolean {
  const x = normal(a), y = normal(b);
  if (x === y) return true;
  // Medidas o calidades distintas (1/2" y 3/4", H-21 y H-25) son recursos distintos.
  const numeros = (t: string) => (t.match(/\d+/g) ?? []).join(',');
  if (numeros(x) !== numeros(y)) return false;
  const p = pares(x), q = pares(y);
  const comunes = [...p].filter((s) => q.has(s)).length;
  return (2 * comunes) / (p.size + q.size || 1) >= 0.75;
}

export function gruposParecidos<T extends { clave: string; tipo: string; nombre: string }>(recursos: T[]): T[][] {
  const libres = [...recursos], grupos: T[][] = [];
  while (libres.length) {
    const grupo = [libres.shift()!];
    for (let i = libres.length - 1; i >= 0; i--) {
      if (libres[i].tipo === grupo[0].tipo && seParecen(libres[i].nombre, grupo[0].nombre)) grupo.push(...libres.splice(i, 1));
    }
    if (grupo.length > 1) grupos.push(grupo);
  }
  return grupos;
}
