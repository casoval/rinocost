import { getCountries, getCountryCallingCode, type CountryCode } from 'libphonenumber-js/max';

/** Un país para el selector del celular y del país de residencia. `prefijo` es el código telefónico con el signo, p. ej. «+591». */
export interface Pais { codigo: CountryCode; nombre: string; prefijo: string }
export interface GrupoPaises { titulo: string; paises: Pais[] }

// Los que más se esperan en RinoCost: Bolivia primero, sus vecinos y los lugares a donde más se emigra o se trabaja.
const FRECUENTES: CountryCode[] = ['BO', 'AR', 'BR', 'CL', 'PE', 'PY', 'CO', 'EC', 'UY', 'VE', 'MX', 'ES', 'US'];
const AMERICA = new Set<string>([
  'AG', 'AI', 'AR', 'AW', 'BB', 'BL', 'BM', 'BO', 'BQ', 'BR', 'BS', 'BZ', 'CA', 'CL', 'CO', 'CR', 'CU', 'CW', 'DM', 'DO', 'EC', 'FK', 'GD', 'GF',
  'GL', 'GP', 'GT', 'GY', 'HN', 'HT', 'JM', 'KN', 'KY', 'LC', 'MF', 'MQ', 'MS', 'MX', 'NI', 'PA', 'PE', 'PM', 'PR', 'PY', 'SR', 'SV', 'SX', 'TC',
  'TT', 'US', 'UY', 'VC', 'VE', 'VG', 'VI',
]);

// Los nombres salen del propio navegador, ya en español: no hay que mantener una lista de 240 países.
const nombres = typeof Intl !== 'undefined' && typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(['es'], { type: 'region' }) : null;
function nombreDe(codigo: string): string {
  try { return nombres?.of(codigo) ?? codigo; } catch { return codigo; }
}

const porNombre = (a: Pais, b: Pais) => a.nombre.localeCompare(b.nombre, 'es');

// Ascensión (AC) y Tristán de Acuña (TA) tienen prefijo propio pero no bandera en la colección; no se ofrecen para no mostrar un ícono roto.
const SIN_BANDERA = new Set<string>(['AC', 'TA']);

export const PAISES: Pais[] = getCountries().filter((c) => !SIN_BANDERA.has(c)).map((c) => ({ codigo: c, nombre: nombreDe(c), prefijo: `+${getCountryCallingCode(c)}` }));
const PORCODIGO = new Map<string, Pais>(PAISES.map((p) => [p.codigo, p]));

export const paisPorCodigo = (codigo: string | null | undefined): Pais | undefined => (codigo ? PORCODIGO.get(codigo.toUpperCase()) : undefined);
export const nombrePais = (codigo: string | null | undefined): string => paisPorCodigo(codigo)?.nombre ?? codigo ?? '';

const esFrecuente = new Set<string>(FRECUENTES);
export const GRUPOS: GrupoPaises[] = [
  { titulo: 'Frecuentes', paises: FRECUENTES.map((c) => PORCODIGO.get(c)).filter((p): p is Pais => !!p) },
  { titulo: 'América', paises: PAISES.filter((p) => AMERICA.has(p.codigo) && !esFrecuente.has(p.codigo)).sort(porNombre) },
  { titulo: 'Resto del mundo', paises: PAISES.filter((p) => !AMERICA.has(p.codigo) && !esFrecuente.has(p.codigo)).sort(porNombre) },
];

/** La bandera (WebP de 64×48, servida desde /banderas). No se usan emojis: en Windows no se dibujan y salen como letras («BO»). */
export const urlBandera = (codigo: string): string => `${import.meta.env.BASE_URL}banderas/${codigo.toLowerCase()}.webp`;

const sinTildes = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();

/** Busca por nombre («boli», «Perú»), por código de país («bo») o por prefijo telefónico («591», «+591»). Sin texto devuelve todos. */
export function buscarPaises(consulta: string): Pais[] {
  const q = sinTildes(consulta);
  if (!q) return GRUPOS.flatMap((g) => g.paises);
  const digitos = q.replace(/^\+/, '');
  if (/^\d+$/.test(digitos)) return PAISES.filter((p) => p.prefijo.slice(1).startsWith(digitos)).sort((a, b) => a.prefijo.length - b.prefijo.length || porNombre(a, b));
  const empiezan: Pais[] = [];
  const contienen: Pais[] = [];
  for (const p of GRUPOS.flatMap((g) => g.paises)) {
    const n = sinTildes(p.nombre);
    if (n.startsWith(q) || p.codigo.toLowerCase() === q) empiezan.push(p);
    else if (n.includes(q)) contienen.push(p);
  }
  return [...empiezan, ...contienen];
}
