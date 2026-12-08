import { useEffect, useState } from 'react';
import type { DatosPliegoOut, ItemOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, RangoBiblioteca, Resumen, limpio, num, useCalculadora } from './comun';

interface Oficio { descripcion: string; personas: string }
interface Equipo { descripcion: string; cantidad: string; horas: string }

/** Horas-hombre y horas-equipo por unidad a partir de lo que produce la cuadrilla en una jornada. La producción la das tú, el pliego o tu biblioteca: la app no la inventa. */
export function Cuadrilla({ item, onActualizar, pliego }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null }) {
  const [produccion, setProduccion] = useState(''); const [pagPliego, setPagPliego] = useState<number | null>(null);
  const [jornada, setJornada] = useState('8'); const [cantidad, setCantidad] = useState(limpio(item.cantidad));
  const [oficios, setOficios] = useState<Oficio[]>([{ descripcion: '', personas: '1' }]);
  const [equipos, setEquipos] = useState<Equipo[]>([]);
  const calc = useCalculadora('cuadrilla');
  const unidad = item.unidad ?? '';

  useEffect(() => {  // rendimiento declarado en el pliego por jornada u hora, en la unidad del ítem
    const norm = (t: string) => t.toLowerCase().replace('²', '2').replace('³', '3');
    const r = pliego?.rendimientos.find((x) => x.unidad === norm(unidad) && (x.por === 'jornada' || x.por === 'hora'));
    if (!r || produccion) return;
    setProduccion(String(r.por === 'hora' ? Number(r.cantidad) * (num(jornada) ?? 8) : Number(r.cantidad))); setPagPliego(r.pagina ?? 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pliego]);

  const cuerpo = () => ({
    produccion_por_jornada: num(produccion) ?? 0, unidad_item: unidad, horas_jornada: num(jornada) ?? 8, cantidad_item: num(cantidad),
    oficios: oficios.filter((o) => num(o.personas)).map((o) => ({ descripcion: o.descripcion, personas: num(o.personas) })),
    equipos: equipos.filter((e) => num(e.cantidad)).map((e) => ({ descripcion: e.descripcion, cantidad: num(e.cantidad), horas_por_jornada: num(e.horas) })),
  });
  const cambiarO = (i: number, c: Partial<Oficio>) => setOficios(oficios.map((o, j) => (j === i ? { ...o, ...c } : o)));
  const cambiarE = (i: number, c: Partial<Equipo>) => setEquipos(equipos.map((e, j) => (j === i ? { ...e, ...c } : e)));

  return (
    <section className="calc-bloque">
      <p className="tenue">horas-hombre por {unidad || 'unidad'} = personas × horas de la jornada ÷ producción de la cuadrilla por jornada. Los nombres de los oficios deberían coincidir con los de tu APU para aplicarse a esa línea.</p>
      <div className="calc-grid">
        <Campo etiqueta={`Producción (${unidad || 'unidades'} por jornada)`} valor={produccion} onCambio={(v) => { setProduccion(v); setPagPliego(null); }} corto chip={pagPliego !== null && <Chip origen="pliego" pagina={pagPliego} />} />
        <Campo etiqueta="Horas de la jornada" valor={jornada} onCambio={setJornada} corto />
        <Campo etiqueta={`Cantidad del ítem (${unidad})`} valor={cantidad} onCambio={setCantidad} corto ayuda="Opcional: da la duración de la cuadrilla" />
      </div>
      <RangoBiblioteca similares={{ descripcion: item.descripcion, unidad: item.unidad, tipo: 'mano_obra', unidad_resultado: 'h' }} etiqueta="Horas-hombre de APU parecidos" unidad={`hr por ${unidad || 'unidad'}`} dec={2} />
      <strong>Oficios</strong>
      <div className="calc-filas">
        {oficios.map((o, i) => (
          <div key={i} className="calc-fila">
            <Campo etiqueta="Oficio" valor={o.descripcion} onCambio={(v) => cambiarO(i, { descripcion: v })} area />
            <Campo etiqueta="Personas" valor={o.personas} onCambio={(v) => cambiarO(i, { personas: v })} corto />
            <button type="button" className="enlace" disabled={oficios.length === 1 && equipos.length === 0} onClick={() => setOficios(oficios.filter((_, j) => j !== i))} aria-label="Quitar oficio">✕</button>
          </div>
        ))}
      </div>
      <button type="button" className="enlace" onClick={() => setOficios([...oficios, { descripcion: '', personas: '1' }])}>+ Agregar oficio</button>
      <strong>Equipos (opcional)</strong>
      <div className="calc-filas">
        {equipos.map((e, i) => (
          <div key={i} className="calc-fila">
            <Campo etiqueta="Equipo" valor={e.descripcion} onCambio={(v) => cambiarE(i, { descripcion: v })} area />
            <Campo etiqueta="Cantidad" valor={e.cantidad} onCambio={(v) => cambiarE(i, { cantidad: v })} corto />
            <Campo etiqueta="Horas de uso por jornada" valor={e.horas} onCambio={(v) => cambiarE(i, { horas: v })} corto ayuda="Vacío = toda la jornada" />
            <button type="button" className="enlace" onClick={() => setEquipos(equipos.filter((_, j) => j !== i))} aria-label="Quitar equipo">✕</button>
          </div>
        ))}
      </div>
      <button type="button" className="enlace" onClick={() => setEquipos([...equipos, { descripcion: '', cantidad: '1', horas: '' }])}>+ Agregar equipo</button>
      <button type="button" className="boton primario" disabled={calc.ocupado || !num(produccion)} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
      {calc.error && <p className="mensaje error" role="alert">{calc.error}</p>}
      {calc.resultado && (<><Resumen r={calc.resultado} /><Avisos avisos={calc.resultado.avisos} /><AplicarLineas item={item} resultado={calc.resultado} onActualizar={onActualizar} /></>)}
    </section>
  );
}
