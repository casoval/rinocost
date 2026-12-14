import { useState } from 'react';
import { mensajeDe } from '../api';
import { cambioDe, useMonedasOpcional } from '../monedaContexto';

/** «Ver precios en…»: la moneda en que esta persona ve los montos (se guarda en sus preferencias, como en «Monedas»). Los precios de la comunidad
 *  y de las bibliotecas siempre están en bolivianos; esto solo cambia cómo se ven. Sin sesión (visitante) no aparece: se ve en bolivianos. */
export function SelectorMonedaVista() {
  const m = useMonedasOpcional();
  const [error, setError] = useState('');
  if (!m || !m.cargado) return null;
  const { defs, pref, cotizaciones, guardarPreferencia } = m;
  const disponibles = defs.filter((d) => cambioDe(d.codigo, pref, cotizaciones) != null);
  if (disponibles.length < 2) return null; // sin cotizaciones solo existe el boliviano: nada que elegir
  async function elegir(codigo: string) {
    setError('');
    try {
      const secundaria = pref.secundaria === codigo ? null : pref.secundaria;
      await guardarPreferencia({ moneda: codigo, secundaria, ver_ambas: pref.ver_ambas && !!secundaria });
    } catch (e) { setError(mensajeDe(e)); }
  }
  return (
    <div className="selector-moneda-vista">
      <label>Ver precios en{' '}
        <select value={pref.moneda} onChange={(e) => void elegir(e.target.value)} aria-label="Moneda en la que ves los precios">
          {disponibles.map((d) => <option key={d.codigo} value={d.codigo}>{d.codigo} · {d.nombre}</option>)}
        </select>
      </label>
      <span className="tenue"> Los precios se guardan en bolivianos; aquí solo cambia cómo los ves.</span>
      {error && <span className="mon-error" role="alert"> {error}</span>}
    </div>
  );
}
