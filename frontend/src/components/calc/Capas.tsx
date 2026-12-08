import { useEffect, useState } from 'react';
import type { DatosPliegoOut, ItemOut, OpcionesExtraOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, Resumen, Selector, Supuestos, num, unidadClave, useCalculadora } from './comun';

const ETIQ = { kg: 'kg', saco: 'sacos' };

/** Kg de adhesivo cerámico, mortero premezclado, yeso u otro producto en polvo por m², según el tamaño de llana o el espesor de la capa. */
export function Capas({ item, onActualizar, pliego, extra }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null; extra: OpcionesExtraOut | null }) {
  const [tipo, setTipo] = useState(/adhesiv|pegamento|cer[aá]mic|porcelanato|azulejo/i.test(item.descripcion) ? 'adhesivo_llana' : 'mortero_premezclado');
  const [llana, setLlana] = useState(''); const [esp, setEsp] = useState(''); const [pagEsp, setPagEsp] = useState<number | null>(null);
  const [doble, setDoble] = useState(false); const [saco, setSaco] = useState(''); const [desp, setDesp] = useState(''); const [propio, setPropio] = useState(''); const [desc, setDesc] = useState('');
  const calc = useCalculadora('capa');
  const enM2 = unidadClave(item.unidad) === 'm2';

  useEffect(() => {   // el espesor que dice el pliego, en mm
    const e = pliego?.espesores[0];
    if (e && !esp) { setEsp(String(Number(e.metros) * 1000)); setPagEsp(e.pagina ?? 0); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pliego]);

  const cuerpo = () => ({ tipo, unidad_item: item.unidad, llana_mm: num(llana), espesor_mm: num(esp), doble_encolado: doble, kg_saco: num(saco), desperdicio_pct: num(desp) ?? 0, consumo_propio: num(propio), descripcion: desc });
  return (
    <section className="calc-bloque">
      <p className="tenue">El consumo verdadero es el de la ficha técnica de tu producto; los valores por defecto son de fichas públicas de adhesivos y morteros.</p>
      <div className="calc-grid">
        <Selector etiqueta="Producto" valor={tipo} onCambio={(v) => { setTipo(v); calc.reiniciar(); }} opciones={extra?.capa ?? [{ clave: 'adhesivo_llana', nombre: 'Adhesivo (por llana)' }]} />
        {tipo === 'adhesivo_llana' && <Campo etiqueta="Llana dentada (mm)" valor={llana} onCambio={setLlana} corto />}
        {tipo !== 'adhesivo_llana' && <Campo etiqueta="Espesor de la capa (mm)" valor={esp} onCambio={(v) => { setEsp(v); setPagEsp(null); }} corto chip={pagEsp !== null && <Chip origen="pliego" pagina={pagEsp} />} />}
        {tipo === 'otro' && <Campo etiqueta="Consumo (kg/m² por mm)" valor={propio} onCambio={setPropio} corto />}
        <Campo etiqueta="Peso del saco (kg)" valor={saco} onCambio={setSaco} corto ayuda="Opcional: da también los sacos" />
        <Campo etiqueta="Desperdicio (%)" valor={desp} onCambio={setDesp} corto />
        <Campo etiqueta="Nombre del producto" valor={desc} onCambio={setDesc} area />
      </div>
      {tipo === 'adhesivo_llana' && <label className="calc-check"><input type="checkbox" checked={doble} onChange={(e) => { setDoble(e.target.checked); calc.reiniciar(); }} />Doble encolado (adhesivo también en el reverso de la pieza)</label>}
      {!enM2 && <p className="mensaje error">Este ítem está en «{item.unidad}»: esta calculadora es para ítems en m².</p>}
      <button type="button" className="boton primario" disabled={calc.ocupado || !enM2} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
      {calc.error && <p className="mensaje error" role="alert">{calc.error}</p>}
      {calc.resultado && (<><Resumen r={calc.resultado} /><Avisos avisos={calc.resultado.avisos} /><Supuestos calc={calc} cuerpo={cuerpo} /><AplicarLineas item={item} resultado={calc.resultado} onActualizar={onActualizar} etiquetas={ETIQ} /></>)}
    </section>
  );
}
