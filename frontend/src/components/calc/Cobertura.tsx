import { useEffect, useState } from 'react';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, RangoBiblioteca, Resumen, Selector, Supuestos, num, useCalculadora } from './comun';

const ETIQ = { l: 'l', gal: 'gal' };

/** Litros de pintura, barniz, sellador o impermeabilizante por m² a partir del rendimiento del producto, las manos y el desperdicio. */
export function Cobertura({ item, onActualizar, pliego, opciones }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null; opciones: OpcionesCalculoOut | null }) {
  const [tipo, setTipo] = useState('latex_interior');
  const [propio, setPropio] = useState(''); const [descripcion, setDescripcion] = useState(''); const [porMano, setPorMano] = useState(true);
  const [pagPliego, setPagPliego] = useState<number | null>(null);
  const calc = useCalculadora('cobertura');
  const galon = Number(opciones?.litros_por_galon ?? '3.785411784');

  useEffect(() => {  // rendimiento declarado en el pliego (m² por litro o por galón)
    const r = pliego?.rendimientos.find((x) => x.unidad === 'm2' && (x.por === 'litro' || x.por === 'galon'));
    if (!r) return;
    const m2l = r.por === 'galon' ? Number(r.cantidad) / galon : Number(r.cantidad);
    setPagPliego(r.pagina ?? 0);
    if (tipo === 'otro') setPropio(String(Number(m2l.toFixed(3))));
    else calc.reiniciar({ rendimiento: { valor: String(Number(m2l.toFixed(3))), origen: 'pliego', pagina: r.pagina } });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pliego, tipo]);

  const cuerpo = () => ({ tipo, unidad_item: item.unidad, rendimiento_por_mano: porMano, rendimiento_propio: num(propio), descripcion });
  const enM2 = (item.unidad ?? '').toLowerCase().replace('²', '2') === 'm2';

  return (
    <section className="calc-bloque">
      <p className="tenue">Usa el rendimiento de la ficha técnica de TU producto; los de la lista son típicos de guías y calculadoras.</p>
      <div className="calc-grid">
        <Selector etiqueta="Producto" valor={tipo} onCambio={(v) => { setTipo(v); calc.reiniciar(); }} opciones={opciones?.cobertura ?? [{ clave: 'latex_interior', nombre: 'Pintura látex interior' }]} />
        {tipo === 'otro' && <Campo etiqueta="Rendimiento (m²/l)" valor={propio} onCambio={(v) => { setPropio(v); setPagPliego(null); }} corto chip={pagPliego !== null && <Chip origen="pliego" pagina={pagPliego} />} />}
        {tipo === 'otro' && <Campo etiqueta="Nombre del producto" valor={descripcion} onCambio={setDescripcion} area />}
      </div>
      <label className="calc-check"><input type="checkbox" checked={porMano} onChange={(e) => setPorMano(e.target.checked)} />El rendimiento es por mano (desmárcalo si la etiqueta da el rendimiento total de todas las manos)</label>
      <RangoBiblioteca consulta="pintura_litros" etiqueta="Pintura por m²" unidad="l/m²" dec={3} />
      {!enM2 && <p className="mensaje error">Este ítem está en «{item.unidad}»: esta calculadora es para ítems en m².</p>}
      <button type="button" className="boton primario" disabled={calc.ocupado || !enM2} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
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
