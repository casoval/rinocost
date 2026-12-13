import { parsePhoneNumberFromString, type CountryCode } from 'libphonenumber-js/max';

/** Un celular ya revisado: `e164` es lo que se guarda («+59171234567») y `pais` el país al que de verdad pertenece. */
export interface TelefonoValido { e164: string; nacional: string; pais: CountryCode }

/** ¿Es un número válido? Si la persona escribió el prefijo de otro país («+34 612…»), manda el prefijo y no el país del selector. */
export function analizarTelefono(texto: string, paisElegido: CountryCode): TelefonoValido | null {
  const t = texto.trim();
  if (!t) return null;
  const p = parsePhoneNumberFromString(t, paisElegido);
  if (!p || !p.isValid()) return null;
  return { e164: p.number, nacional: p.formatNational(), pais: p.country ?? paisElegido };
}

/** Si el texto empieza con «+» y se reconoce el país, lo devuelve (para cambiar la bandera sola al pegar un número internacional). */
export function paisDelPrefijo(texto: string): CountryCode | null {
  const t = texto.trim();
  if (!t.startsWith('+')) return null;
  return parsePhoneNumberFromString(t)?.country ?? null;
}

/** Un número guardado en E.164, en la forma en que se escribe dentro de su país (para volver a mostrarlo en el formulario). */
export function nacionalDe(e164: string | null | undefined, pais: CountryCode): string {
  if (!e164) return '';
  const p = parsePhoneNumberFromString(e164, pais);
  return p ? p.formatNational() : e164;
}
