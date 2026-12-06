import { useEffect, useState } from 'react';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, Resumen, Selector, Supuestos, num, useCalculadora } from './comun';

const ETIQ = { bolsa: 'bolsas', kg: 'kg', m3: 'm³', l: 'l' };
const ES_MORTERO = /mortero|revoque|enlucido|carpeta|estuco|pa[ñn]eteo/i;

/** Cemento, arena, grava y agua de un hormigón, mortero, contrapiso, carpeta o revoque, a partir de la dosificación en volumen. */
export function Mezclas({ item, onActualizar, pliego, opciones }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null; opciones: OpcionesCalculoOut | null }) {
  const unidad = (item.unidad ?? '').toLowerCase().replace('²', '2').replace('³', '3');
  const [tipo, setTipo] = useState(ES_MORTERO.test(item.descripcion) ? 'mortero' : 'hormigon');
  const [dosif, setDosif] = useState(''); const [dosifPliego, setDosifPliego] = useState<number | null>(null);
  const [espesor, setEspesor] = useState(''); const [espPliego, setEspPliego] = useState<number | null>(null);
  const [seccion, setSeccion] = useState(''); const [bolsa, setBolsa] = useState('50'); const [ac, setAc] = useState(''); const [desp, setDesp] = useState('');
  const calc = useCalculadora('mezcla');

  useEffect(() => {  // precarga lo que dice el pliego, una sola vez
    const d = pliego?.dosificaciones[0]; if (d && !dosif) { setDosif(d.valor); setDosifPliego(d.pagina ?? 0); }
    const e = pliego?.espesores[0]; if (e && !espesor && unidad === 'm2') { setEspesor(e.metros); setEspPliego(e.pagina ?? 0); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pliego]);

  const minimo = pliego?.cemento_minimo;
  const cuerpo = () => ({
    tipo, dosificacion: dosif, unidad_item: item.unidad, espesor_m: num(espesor), seccion_m2: num(seccion), kg_bolsa: num(bolsa) ?? 50,
    relacion_agua_cemento: num(ac), desperdicio_pct: num(desp) ?? 0, cemento_minimo_kg_m3: minimo ? Number(minimo.kg_m3) : undefined,
  });

  return (
    <section className="calc-bloque">
      <p className="tenue">Teórico: reparte el volumen suelto según la dosificación. No reemplaza la dosificación de laboratorio ni la tabla de tu proveedor.</p>
      <div className="calc-grid">
        <Selector etiqueta="Mezcla" valor={tipo} onCambio={(v) => { setTipo(v); calc.reiniciar(); }} opciones={opciones?.mezcla ?? [{ clave: 'hormigon', nombre: 'Hormigón' }, { clave: 'mortero', nombre: 'Mortero' }]} />
        <Campo etiqueta="Dosificación (1:2:3 o 1:4)" valor={dosif} onCambio={(v) => { setDosif(v); setDosifPliego(null); }} corto chip={dosifPliego !== null && <Chip origen="pliego" pagina={dosifPliego} />} />
        {unidad === 'm2' && <Campo etiqueta="Espesor (m)" valor={espesor} onCambio={(v) => { setEspesor(v); setEspPliego(null); }} corto chip={espPliego !== null && <Chip origen="pliego" pagina={espPliego} />} />}
        {unidad === 'm' && <Campo etiqueta="Sección (m²)" valor={seccion} onCambio={setSeccion} corto />}
        <Campo etiqueta="Peso de la bolsa (kg)" valor={bolsa} onCambio={setBolsa} corto />
        <Campo etiqueta="Relación agua/cemento" valor={ac} onCambio={setAc} corto ayuda="Opcional: con ella se agrega el agua" />
        <Campo etiqueta="Desperdicio (%)" valor={desp} onCambio={setDesp} corto ayuda="Vacío = 0 %" />
      </div>
      {pliego && pliego.dosificaciones.length > 1 && (
        <p className="tenue">Otras dosificaciones en el pliego: {pliego.dosificaciones.slice(1).map((d) => <button key={d.valor} type="button" className="enlace" onClick={() => { setDosif(d.valor); setDosifPliego(d.pagina ?? 0); }}>{d.valor}{d.pagina ? ` (p. ${d.pagina})` : ''}</button>)}</p>
      )}
      {minimo && <p className="calc-hint">El pliego pide al menos {minimo.kg_m3} kg de cemento por m³{minimo.pagina ? ` (p. ${minimo.pagina})` : ''}: se verifica abajo.</p>}
      {!['m3', 'm2', 'm'].includes(unidad) && <p className="mensaje error">Este ítem está en «{item.unidad}»: la calculadora de mezclas necesita m³, m² o m.</p>}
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
