import type { CountryCode } from 'libphonenumber-js/max';
import type { PerfilPersonal } from './api';
import { paisPorCodigo } from './paises';
import { nacionalDe } from './telefono';

export interface Datos {
  nombres: string; apellidos: string; nacimiento: string; pais: CountryCode | ''; ciudad: string;
  telefonoPais: CountryCode; telefono: string;
  profesion: string; profesionOtro: string; empresa: string; comoSupo: string; comoSupoDetalle: string;
  novedades: boolean; terminos: boolean;
}

const PAIS_POR_DEFECTO: CountryCode = 'BO';
export const FECHA_MINIMA = '1900-01-01';

/** Fecha (AAAA-MM-DD, hora local) en la que alguien cumple justo `edad` años hoy: quien nació después es menor. */
export function fechaMaximaDeNacimiento(edad: number, hoy: Date = new Date()): string {
  const y = hoy.getFullYear() - edad;
  const m = String(hoy.getMonth() + 1).padStart(2, '0');
  const d = String(hoy.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

const esPais = (c: string | null | undefined): c is CountryCode => !!paisPorCodigo(c);

export function datosIniciales(p: PerfilPersonal): Datos {
  const pais = esPais(p.pais) ? p.pais : '';
  const telefonoPais = esPais(p.telefono_pais) ? p.telefono_pais : pais || PAIS_POR_DEFECTO;
  return {
    nombres: p.nombres ?? '', apellidos: p.apellidos ?? '', nacimiento: p.fecha_nacimiento ?? '', pais: pais || PAIS_POR_DEFECTO, ciudad: p.ciudad ?? '',
    telefonoPais, telefono: nacionalDe(p.telefono, telefonoPais),
    profesion: p.profesion ?? '', profesionOtro: p.profesion_otro ?? '', empresa: p.empresa ?? '', comoSupo: p.como_supo ?? '', comoSupoDetalle: p.como_supo_detalle ?? '',
    novedades: p.acepta_novedades, terminos: p.acepto_terminos,
  };
}

/** Qué paso corrige cada mensaje del servidor (para volver al paso que tiene el dato malo). */
export const pasoDelError = (mensaje: string): 1 | 2 => (/nombres|apellidos|país|celular|nacimiento|mayor de/i.test(mensaje) ? 1 : 2);
