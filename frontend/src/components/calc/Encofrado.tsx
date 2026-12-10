import { useState } from 'react';
import type { ItemOut, OpcionesExtraOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, RangoBiblioteca, Resumen, Selector, Supuestos, num, unidadClave, useCalculadora } from './comun';

const ETIQ = { m3: 'm³', pt: 'pies tablares', kg: 'kg', m2: 'm²' };
const ELEMENTO_POR_TEXTO: [RegExp, string][] = [[/zapata|cimiento aislado|plinto/i, 'cimiento_aislado'], [/sobrecimiento|cimiento corrido|cimiento/i, 'cimiento_corrido'], [/columna|pilar/i, 'columna'],
  [/viga|dintel|cadena/i, 'viga'], [/losa|forjado|entrepiso|rampa/i, 'losa'], [/muro|pared|tabique/i, 'muro']];

/** Madera y puntillas del encofrado: por m² de molde, o por m³ de hormigón a partir de la forma del elemento. */
export function Encofrado({ item, onActualizar, extra }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; extra: OpcionesExtraOut | null }) {
  const u = unidadClave(item.unidad);
  const [elemento, setElemento] = useState(ELEMENTO_POR_TEXTO.find(([rx]) => rx.test(item.descripcion))?.[1] ?? 'columna');
  const [material, setMaterial] = useState('madera');
  const [dims, setDims] = useState<Record<string, string>>({});
  const [desp, setDesp] = useState(''); const [descripcion, setDescripcion] = useState('');
  const calc = useCalculadora('encofrado');
  const el = extra?.encofrado.elementos.find((e) => e.clave === elemento);
  const etiquetas = extra?.encofrado.etiquetas_dims ?? {};
  const cuerpo = () => ({
    elemento, material, unidad_item: item.unidad, desperdicio_pct: num(desp) ?? 0, descripcion,
    dims: Object.fromEntries(Object.entries(dims).filter(([k, v]) => el?.dims.includes(k) && num(v) !== undefined).map(([k, v]) => [k, num(v)])),
  });
  return (
    <section className="calc-bloque">
      <p className="tenue">Madera por m² según las normas de consumo de encofrado (con un uso; con más usos baja). Para un ítem en m³ de hormigón, los m² de molde salen de la forma del elemento.</p>
      <div className="calc-grid">
        <Selector etiqueta="Elemento" valor={elemento} onCambio={(v) => { setElemento(v); calc.reiniciar(); }} opciones={extra?.encofrado.elementos ?? [{ clave: 'columna', nombre: 'Columna' }]} />
        <Selector etiqueta="Material del molde" valor={material} onCambio={(v) => { setMaterial(v); calc.reiniciar(); }} opciones={extra?.encofrado.materiales ?? [{ clave: 'madera', nombre: 'Madera' }]} />
        {u === 'm3' && el?.dims.map((k) => <Campo key={k} etiqueta={etiquetas[k] ?? k} valor={dims[k] ?? ''} onCambio={(v) => setDims({ ...dims, [k]: v })} corto />)}
        <Campo etiqueta="Desperdicio adicional (%)" valor={desp} onCambio={setDesp} corto ayuda="La norma de madera ya incluye desperdicios; vacío = 0 %" />
        <Campo etiqueta="Nombre de la línea" valor={descripcion} onCambio={setDescripcion} area />
      </div>
      {u !== 'm2' && u !== 'm3' && <p className="mensaje error">Este ítem está en «{item.unidad}»: la calculadora de encofrado necesita m² de molde o m³ de hormigón.</p>}
      {u === 'm3' && <p className="calc-hint">Ítem en m³ de hormigón: indica las medidas del elemento para calcular los m² de molde por m³.</p>}
      <RangoBiblioteca consulta="encofrado_madera" etiqueta="Madera de encofrado por m²" unidad="m³/m²" dec={4} />
      <button type="button" className="boton primario" disabled={calc.ocupado || (u !== 'm2' && u !== 'm3')} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
      {calc.error && <p className="mensaje error" role="alert">{calc.error}</p>}
      {calc.resultado && (<><Resumen r={calc.resultado} /><Avisos avisos={calc.resultado.avisos} /><Supuestos calc={calc} cuerpo={cuerpo} /><AplicarLineas item={item} resultado={calc.resultado} onActualizar={onActualizar} etiquetas={ETIQ} /></>)}
    </section>
  );
}
