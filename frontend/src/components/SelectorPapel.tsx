import { useEffect, useState } from 'react';
import { api } from '../api';
import type { DisenoOut, OpcionesPapel, OrientacionElegida, PapelFormulario } from '../types';
import './descargas.css';

const CLAVE = 'rinocost.papelFormularios';
export const DISENO_CLASICO = 'predefinido:clasico';

export const PAPELES: { valor: PapelFormulario; titulo: string }[] = [
  { valor: 'carta', titulo: 'Carta (21,6 × 27,9 cm)' },
  { valor: 'a4', titulo: 'A4 (21 × 29,7 cm)' },
  { valor: 'oficio', titulo: 'Oficio (21,6 × 33 cm)' },
  { valor: 'doble_carta', titulo: 'Doble carta · tabloide (27,9 × 43,2 cm)' },
];

export const ORIENTACIONES: { valor: OrientacionElegida; titulo: string }[] = [
  { valor: 'auto', titulo: 'Automática' },
  { valor: 'vertical', titulo: 'Vertical' },
  { valor: 'horizontal', titulo: 'Horizontal' },
];

const PREDETERMINADAS: OpcionesPapel = { papel: 'carta', orientacion: 'auto', diseno: DISENO_CLASICO };

function leer(): OpcionesPapel {
  try {
    const g = JSON.parse(localStorage.getItem(CLAVE) ?? 'null') as Partial<OpcionesPapel> | null;
    return {
      papel: PAPELES.some((p) => p.valor === g?.papel) ? g!.papel! : PREDETERMINADAS.papel,
      orientacion: ORIENTACIONES.some((o) => o.valor === g?.orientacion) ? g!.orientacion! : PREDETERMINADAS.orientacion,
      diseno: typeof g?.diseno === 'string' && g.diseno ? g.diseno : PREDETERMINADAS.diseno,
    };
  } catch {
    return PREDETERMINADAS;  // sin almacenamiento o dato dañado: se usan los valores de siempre
  }
}

/** Papel, orientación y diseño elegidos para B-1 y B-2; se recuerdan en este navegador y valen para el menú y para la hoja del ítem. */
export function usePapelFormularios(): [OpcionesPapel, (o: OpcionesPapel) => void] {
  const [opciones, setOpciones] = useState<OpcionesPapel>(leer);
  const cambiar = (o: OpcionesPapel) => {
    setOpciones(o);
    try { localStorage.setItem(CLAVE, JSON.stringify(o)); } catch { /* no se pudo recordar: la elección sigue valiendo ahora */ }
  };
  return [opciones, cambiar];
}

/** Lista de diseños (de la app y propios) para elegir uno; la usa el cronograma. Sin lista, no se muestra. */
export function SelectorDiseno({ valor, onCambiar }: { valor: string; onCambiar: (clave: string) => void }) {
  const [disenos, setDisenos] = useState<DisenoOut[]>([]);
  useEffect(() => {
    let vivo = true;
    api.disenos().then((r) => {
      if (!vivo) return;
      setDisenos(r.disenos);
      if (!r.disenos.some((d) => d.clave === valor)) onCambiar(DISENO_CLASICO);
    }).catch(() => undefined);
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (disenos.length === 0) return null;
  return (
    <label>Diseño{' '}
      <select value={valor} onChange={(e) => onCambiar(e.target.value)}
        title="Letra, colores, encabezado, pie, logo y marca de agua. «Clásico» es el cronograma de siempre. Se crean en «Diseño de formularios».">
        <optgroup label="De la app">
          {disenos.filter((d) => !d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}
        </optgroup>
        {disenos.some((d) => d.propio) && (
          <optgroup label="Mis diseños">
            {disenos.filter((d) => d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}
          </optgroup>
        )}
      </select>
    </label>
  );
}

/** Dos listas más una de diseño: tamaño de papel, orientación y diseño de la hoja (B-1 y B-2, en PDF y en Excel). */
export function SelectorPapel({ opciones, onCambiar }: { opciones: OpcionesPapel; onCambiar: (o: OpcionesPapel) => void }) {
  const [disenos, setDisenos] = useState<DisenoOut[]>([]);

  useEffect(() => {
    let vivo = true;
    api.disenos().then((r) => {
      if (!vivo) return;
      setDisenos(r.disenos);
      // si el diseño recordado ya no existe (se borró), se vuelve al clásico en vez de pedir un diseño que dará error
      if (!r.disenos.some((d) => d.clave === opciones.diseno)) onCambiar({ ...opciones, diseno: DISENO_CLASICO });
    }).catch(() => undefined);  // sin lista, el selector de diseño no se muestra y todo sigue con el clásico
    return () => { vivo = false; };
    // solo al abrir: la lista no cambia mientras el menú está a la vista
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
      {disenos.length > 0 && (
        <label>Diseño{' '}
          <select
            value={opciones.diseno}
            title="Letra, colores, encabezado, pie y marca de agua. Se crean y se guardan en «Diseño de formularios»."
            onChange={(e) => onCambiar({ ...opciones, diseno: e.target.value })}
          >
            <optgroup label="De la app">
              {disenos.filter((d) => !d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}
            </optgroup>
            {disenos.some((d) => d.propio) && (
              <optgroup label="Mis diseños">
                {disenos.filter((d) => d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}
              </optgroup>
            )}
          </select>
        </label>
      )}
    </div>
  );
}
