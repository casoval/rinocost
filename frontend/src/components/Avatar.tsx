import { urlFoto } from '../api';

const iniciales = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join('') || '?';

/** Un tono estable por persona (mismo nombre, mismo color), para que las iniciales no se vean todas iguales. */
const tono = (n: string) => { let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };

interface Props { nombre: string; foto?: string | null; tamano?: number; className?: string }

/** Foto de perfil o, si no tiene, sus iniciales sobre un color. Decorativo: el nombre ya se lee al lado. */
export function Avatar({ nombre, foto, tamano = 36, className }: Props) {
  const estilo = { width: tamano, height: tamano, fontSize: Math.round(tamano * 0.38) };
  if (foto) return <img className={`avatar ${className ?? ''}`} style={estilo} src={urlFoto(foto)} alt="" width={tamano} height={tamano} loading="lazy" />;
  const h = tono(nombre);
  return <span className={`avatar ${className ?? ''}`} aria-hidden="true" style={{ ...estilo, background: `linear-gradient(135deg, hsl(${h} 70% 52%), hsl(${(h + 40) % 360} 75% 42%))` }}>{iniciales(nombre)}</span>;
}
