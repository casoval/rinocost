import { useState } from 'react';
import type { OpcionesPapel, OrientacionElegida, PapelFormulario } from '../types';
import './descargas.css';

const CLAVE = 'rinocost.papelFormularios';

export const PAPELES: { valor: PapelFormulario; titulo: string }[] = [
  { valor: 'carta', titulo: 'Carta (21,6 × 27,9 cm)' },
  { valor: 'a4', titulo: 'A4 (21 × 29,7 cm)' },
  { valor: 'oficio', titulo: 'Oficio (21,6 × 33 cm)' },
  { valor: 'doble_carta', titulo: 'Doble carta · tabloide (27,9 × 43,2 cm)' },
];

const ORIENTACIONES: { valor: OrientacionElegida; titulo: string }[] = [
  { valor: 'auto', titulo: 'Automática' },
  { valor: 'vertical', titulo: 'Vertical' },
  { valor: 'horizontal', titulo: 'Horizontal' },
];

const PREDETERMINADAS: OpcionesPapel = { papel: 'carta', orientacion: 'auto' };

function leer(): OpcionesPapel {
  try {
    const g = JSON.parse(localStorage.getItem(CLAVE) ?? 'null') as Partial<OpcionesPapel> | null;
    return {
      papel: PAPELES.some((p) => p.valor === g?.papel) ? g!.papel! : PREDETERMINADAS.papel,
      orientacion: ORIENTACIONES.some((o) => o.valor === g?.orientacion) ? g!.orientacion! : PREDETERMINADAS.orientacion,
    };
  } catch {
    return PREDETERMINADAS;  // sin almacenamiento o dato dañado: se usan los valores de siempre
  }
}

/** Papel y orientación elegidos para B-1 y B-2; se recuerdan en este navegador y valen para el menú y para la hoja del ítem. */
export function usePapelFormularios(): [OpcionesPapel, (o: OpcionesPapel) => void] {
  const [opciones, setOpciones] = useState<OpcionesPapel>(leer);
  const cambiar = (o: OpcionesPapel) => {
    setOpciones(o);
    try { localStorage.setItem(CLAVE, JSON.stringify(o)); } catch { /* no se pudo recordar: la elección sigue valiendo ahora */ }
  };
  return [opciones, cambiar];
}

/** Dos listas: tamaño de papel y orientación de la hoja (B-1 y B-2, en PDF y en Excel). */
export function SelectorPapel({ opciones, onCambiar }: { opciones: OpcionesPapel; onCambiar: (o: OpcionesPapel) => void }) {
  return (
    <div className="selector-papel">
      <label>Papel{' '}
        <select value={opciones.papel} onChange={(e) => onCambiar({ ...opciones, papel: e.target.value as PapelFormulario })}>
          {PAPELES.map((p) => <option key={p.valor} value={p.valor}>{p.titulo}</option>)}
        </select>
      </label>
      <label>Orientación{' '}
        <select
          value={opciones.orientacion}
          title="Automática: el PDF sale vertical y, en Excel, cada hoja conserva su orientación habitual (el análisis de precios, apaisado)."
          onChange={(e) => onCambiar({ ...opciones, orientacion: e.target.value as OrientacionElegida })}
        >
          {ORIENTACIONES.map((o) => <option key={o.valor} value={o.valor}>{o.titulo}</option>)}
        </select>
      </label>
    </div>
  );
}
