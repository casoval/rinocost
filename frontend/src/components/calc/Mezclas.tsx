import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, ProyectoOut, ResistenciaOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, RangoBiblioteca, Resumen, Selector, Supuestos, fmt, num, useCalculadora } from './comun';

const ETIQ = { bolsa: 'bolsas', kg: 'kg', m3: 'm³', l: 'l' };
const ES_MORTERO = /mortero|revoque|enlucido|carpeta|estuco|pa[ñn]eteo/i;

/** Cemento, arena, grava, agua (y piedra en el hormigón ciclópeo) de un hormigón, mortero, contrapiso, carpeta o revoque, a partir de la dosificación en volumen. */
export function Mezclas({ item, onActualizar, pliego, opciones }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null; opciones: OpcionesCalculoOut | null }) {
  const unidad = (item.unidad ?? '').toLowerCase().replace('²', '2').replace('³', '3');
  const [tipo, setTipo] = useState(ES_MORTERO.test(item.descripcion) ? 'mortero' : 'hormigon');
  const [dosif, setDosif] = useState(''); const [dosifPliego, setDosifPliego] = useState<number | null>(null);
  const [espesor, setEspesor] = useState(''); const [espPliego, setEspPliego] = useState<number | null>(null);
  const [seccion, setSeccion] = useState(''); const [bolsa, setBolsa] = useState('50'); const [ac, setAc] = useState(''); const [desp, setDesp] = useState('');
  const [piedra, setPiedra] = useState(/ciclo?pe|h[°º]c[°º]/i.test(item.descripcion) ? '40' : '');
  const calc = useCalculadora('mezcla');

  // resistencia del hormigón: referencia de cemento por m³ y dosificaciones que la alcanzan
  const [fck, setFck] = useState(''); const [fckUnidad, setFckUnidad] = useState<'kg/cm2' | 'MPa'>('kg/cm2'); const [fckPliego, setFckPliego] = useState<number | null>(null);
  const [resist, setResist] = useState<ResistenciaOut | null>(null); const [errResist, setErrResist] = useState('');

  useEffect(() => {  // precarga lo que dice el pliego, una sola vez
    const d = pliego?.dosificaciones[0]; if (d && !dosif) { setDosif(d.valor); setDosifPliego(d.pagina ?? 0); }
    const e = pliego?.espesores[0]; if (e && !espesor && unidad === 'm2') { setEspesor(e.metros); setEspPliego(e.pagina ?? 0); }
    const r = pliego?.resistencias[0]; if (r && !fck) { setFck(String(Number(r.kg_cm2))); setFckUnidad('kg/cm2'); setFckPliego(r.pagina ?? 0); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pliego]);

  const minimo = pliego?.cemento_minimo;
  const cuerpo = () => ({
    tipo, dosificacion: dosif, unidad_item: item.unidad, espesor_m: num(espesor), seccion_m2: num(seccion), kg_bolsa: num(bolsa) ?? 50,
    relacion_agua_cemento: num(ac), desperdicio_pct: num(desp) ?? 0, cemento_minimo_kg_m3: minimo ? Number(minimo.kg_m3) : undefined, piedra_pct: num(piedra),
  });

  async function consultarResistencia() {
    setErrResist('');
    const v = num(fck); if (v === undefined) { setErrResist('Escribe la resistencia.'); return; }
    try {
      const ed = calc.ediciones;
      setResist(await api.resistencia({ ...(fckUnidad === 'MPa' ? { fck_mpa: v } : { fck_kgcm2: v }), factor_volumen: num(ed.factor_volumen?.valor ?? '') ?? (tipo === 'hormigon' ? 1.58 : 1.45), densidad_cemento: num(ed.densidad_cemento?.valor ?? '') ?? 1450 }));
    } catch (e) { setResist(null); setErrResist(mensajeDe(e)); }
  }

  return (
    <section className="calc-bloque">
      <p className="tenue">Teórico: reparte el volumen suelto según la dosificación. No reemplaza la dosificación de laboratorio ni la tabla de tu proveedor.</p>
      <div className="calc-grid">
        <Selector etiqueta="Mezcla" valor={tipo} onCambio={(v) => { setTipo(v); calc.reiniciar(); setResist(null); }} opciones={opciones?.mezcla ?? [{ clave: 'hormigon', nombre: 'Hormigón' }, { clave: 'mortero', nombre: 'Mortero' }]} />
        <Campo etiqueta="Dosificación (1:2:3 o 1:4)" valor={dosif} onCambio={(v) => { setDosif(v); setDosifPliego(null); }} corto chip={dosifPliego !== null && <Chip origen="pliego" pagina={dosifPliego} />} />
        {unidad === 'm2' && <Campo etiqueta="Espesor (m)" valor={espesor} onCambio={(v) => { setEspesor(v); setEspPliego(null); }} corto chip={espPliego !== null && <Chip origen="pliego" pagina={espPliego} />} />}
        {unidad === 'm' && <Campo etiqueta="Sección (m²)" valor={seccion} onCambio={setSeccion} corto />}
        <Campo etiqueta="Peso de la bolsa (kg)" valor={bolsa} onCambio={setBolsa} corto />
        <Campo etiqueta="Relación agua/cemento" valor={ac} onCambio={setAc} corto ayuda="Opcional: con ella se agrega el agua" />
        <Campo etiqueta="Desperdicio (%)" valor={desp} onCambio={setDesp} corto ayuda="Vacío = 0 %" />
        {tipo === 'hormigon' && <Campo etiqueta="Piedra desplazadora (%)" valor={piedra} onCambio={setPiedra} corto ayuda="Solo en hormigón ciclópeo: parte del volumen la ocupa piedra y solo el resto lleva mezcla" />}
      </div>
      {pliego && pliego.dosificaciones.length > 1 && (
        <p className="tenue">Otras dosificaciones en el pliego: {pliego.dosificaciones.slice(1).map((d) => <button key={d.valor} type="button" className="enlace" onClick={() => { setDosif(d.valor); setDosifPliego(d.pagina ?? 0); }}>{d.valor}{d.pagina ? ` (p. ${d.pagina})` : ''}</button>)}</p>
      )}
      {minimo && <p className="calc-hint">El pliego pide al menos {minimo.kg_m3} kg de cemento por m³{minimo.pagina ? ` (p. ${minimo.pagina})` : ''}: se verifica abajo.</p>}
      {!['m3', 'm2', 'm'].includes(unidad) && <p className="mensaje error">Este ítem está en «{item.unidad}»: la calculadora de mezclas necesita m³, m² o m.</p>}

      {tipo === 'hormigon' && (
        <details className="calc-ref" open={fckPliego !== null}>
          <summary>¿Qué dosificación corresponde a la resistencia del hormigón?</summary>
          <div className="calc-grid">
            <Campo etiqueta="Resistencia f'c" valor={fck} onCambio={(v) => { setFck(v); setFckPliego(null); }} corto chip={fckPliego !== null && <Chip origen="pliego" pagina={fckPliego} />} />
            <label className="calc-campo"><span>Unidad</span>
              <select className="mini" value={fckUnidad} onChange={(e) => setFckUnidad(e.target.value as 'kg/cm2' | 'MPa')}><option value="kg/cm2">kg/cm²</option><option value="MPa">MPa</option></select>
            </label>
            <button type="button" className="boton" onClick={() => void consultarResistencia()}>Ver cemento por resistencia</button>
          </div>
          {errResist && <p className="mensaje error" role="alert">{errResist}</p>}
          {resist && (
            <>
              <p>Para {fmt(resist.fck_kgcm2, 0)} kg/cm² ({fmt(resist.fck_mpa, 1)} MPa) las referencias dan <strong>{fmt(resist.cemento_minimo, 0)} a {fmt(resist.cemento_maximo, 0)} kg de cemento por m³</strong>. Dosificaciones usuales, con el factor y la densidad de abajo:</p>
              <p>{resist.candidatas.map((c) => (
                <button key={c.dosificacion} type="button" className={`calc-candidata${c.dentro ? ' dentro' : ''}`} onClick={() => { setDosif(c.dosificacion.replace(/\.5/g, ',5')); setDosifPliego(null); }} title={c.dentro ? 'Alcanza el cemento de referencia' : c.bajo ? 'Queda corta de cemento' : 'Lleva más cemento que la referencia'}>
                  {c.dosificacion.replace(/\.5/g, ',5')} · {fmt(c.cemento_kg_m3, 0)} kg/m³ {c.dentro ? '✓' : c.bajo ? '↓' : '↑'}
                </button>
              ))}</p>
              <details><summary className="tenue">Fuentes de la referencia</summary>
                <ul>{resist.puntos.map((p, i) => <li key={i}>{p.fck} kg/cm²: {p.minimo === p.maximo ? fmt(p.minimo, 0) : `${fmt(p.minimo, 0)}–${fmt(p.maximo, 0)}`} kg/m³ · <a href={p.url} target="_blank" rel="noreferrer">{p.fuente}</a></li>)}</ul>
              </details>
              <p className="tenue">{resist.aviso}</p>
            </>
          )}
        </details>
      )}
      <RangoBiblioteca consulta={tipo === 'hormigon' ? 'cemento_hormigon' : 'cemento_mortero'} etiqueta={`Cemento por m³ de ${tipo === 'hormigon' ? 'hormigón' : 'mortero'}`} unidad="kg/m³" dec={0} kgBolsa={num(bolsa) ?? 50} />
      <button type="button" className="boton primario" disabled={calc.ocupado} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
      {calc.error && <p className="mensaje error" role="alert">{calc.error}</p>}
      {calc.resultado && (
        <>
          <Resumen r={calc.resultado} />
          <Avisos avisos={calc.resultado.avisos} />
          <Supuestos calc={calc} cuerpo={cuerpo} />
          <AplicarLineas item={item} resultado={calc.resultado} onActualizar={onActualizar} etiquetas={ETIQ} />
        </>
      )}
    </section>
  );
}
