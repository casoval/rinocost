import { useState } from 'react';
import type { ItemOut, OpcionesExtraOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Resumen, num, useCalculadora } from './comun';

type Modo = 'perfiles' | 'madera';
interface Comp { tipo: string; dims: Record<string, string>; cantidad: string; descripcion: string }
const ETIQ = { kg: 'kg', m3: 'm³', pt: 'pies tablares', m: 'm' };

/** Peso de acero estructural (planchas, barras, tubos, ángulos, perfiles de catálogo) y volumen de madera en m³ y pies tablares. */
export function Estructuras({ item, onActualizar, extra }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; extra: OpcionesExtraOut | null }) {
  const [modo, setModo] = useState<Modo>(/madera|cercha|list[oó]n|cuart[oó]n|tabl[oó]n|entablado/i.test(item.descripcion) ? 'madera' : 'perfiles');
  const tipos = extra?.perfiles.tipos ?? [{ clave: 'plancha', nombre: 'Plancha (por m²)', dims: ['e'], unidad: 'm²' }];
  const etq = extra?.perfiles.etiquetas_dims ?? {};

  const [comps, setComps] = useState<Comp[]>([{ tipo: tipos[0].clave, dims: {}, cantidad: '', descripcion: '' }]);
  const [despP, setDespP] = useState('');
  const cP = useCalculadora('perfiles');
  const cuerpoP = () => ({
    unidad_item: item.unidad, desperdicio_pct: num(despP) ?? 0,
    componentes: comps.filter((c) => num(c.cantidad)).map((c) => ({
      tipo: c.tipo, cantidad: num(c.cantidad), descripcion: c.descripcion,
      dims: Object.fromEntries((tipos.find((t) => t.clave === c.tipo)?.dims ?? []).filter((k) => num(c.dims[k] ?? '') !== undefined).map((k) => [k, num(c.dims[k])])),
    })),
  });
  const cambiar = (i: number, c: Partial<Comp>) => setComps(comps.map((x, j) => (j === i ? { ...x, ...c } : x)));

  const [ancho, setAncho] = useState(''); const [esp, setEsp] = useState(''); const [ml, setMl] = useState(''); const [piezas, setPiezas] = useState(''); const [largo, setLargo] = useState('');
  const [porPiezas, setPorPiezas] = useState(false); const [despM, setDespM] = useState(''); const [descM, setDescM] = useState('');
  const cM = useCalculadora('madera');
  const cuerpoM = () => ({ ancho_cm: num(ancho) ?? 0, espesor_cm: num(esp) ?? 0, unidad_item: item.unidad, desperdicio_pct: num(despM) ?? 0, descripcion: descM,
    ...(porPiezas ? { piezas_por_unidad: num(piezas), largo_m: num(largo) } : { ml_por_unidad: num(ml) }) });

  const pie = (c: ReturnType<typeof useCalculadora>) => (
    <>
      {c.error && <p className="mensaje error" role="alert">{c.error}</p>}
      {c.resultado && (<><Resumen r={c.resultado} /><Avisos avisos={c.resultado.avisos} /><AplicarLineas item={item} resultado={c.resultado} onActualizar={onActualizar} etiquetas={ETIQ} /></>)}
    </>
  );

  return (
    <section className="calc-bloque">
      <div className="calc-subtabs" role="tablist">
        {([['perfiles', 'Perfiles de acero'], ['madera', 'Madera (pies tablares)']] as const).map(([k, t]) => (
          <button key={k} type="button" role="tab" aria-selected={modo === k} className={modo === k ? 'activa' : ''} onClick={() => setModo(k)}>{t}</button>
        ))}
      </div>
      {modo === 'perfiles' && (
        <>
          <p className="tenue">Pesos nominales a partir de la geometría (área × 7.850 kg/m³), sin radios de esquina. Para perfiles I, U o C usa «Perfil de catálogo» con el peso del fabricante. «Cantidad» es la longitud (o los m² de plancha) que lleva cada unidad del ítem.</p>
          <div className="calc-filas">
            {comps.map((c, i) => {
              const t = tipos.find((x) => x.clave === c.tipo) ?? tipos[0];
              return (
                <div key={i} className="calc-fila">
                  <label className="calc-campo"><span>Perfil</span>
                    <select className="mini" value={c.tipo} onChange={(e) => cambiar(i, { tipo: e.target.value, dims: {} })}>{tipos.map((x) => <option key={x.clave} value={x.clave}>{x.nombre}</option>)}</select>
                  </label>
                  {t.dims.map((k) => <Campo key={k} etiqueta={etq[k] ?? k} valor={c.dims[k] ?? ''} onCambio={(v) => cambiar(i, { dims: { ...c.dims, [k]: v } })} corto />)}
                  <Campo etiqueta={`Cantidad (${t.unidad} por unidad)`} valor={c.cantidad} onCambio={(v) => cambiar(i, { cantidad: v })} corto />
                  <Campo etiqueta="Nombre" valor={c.descripcion} onCambio={(v) => cambiar(i, { descripcion: v })} area />
                  <button type="button" className="enlace" disabled={comps.length === 1} onClick={() => setComps(comps.filter((_, j) => j !== i))} aria-label="Quitar perfil">✕</button>
                </div>
              );
            })}
          </div>
          <button type="button" className="enlace" onClick={() => setComps([...comps, { tipo: tipos[0].clave, dims: {}, cantidad: '', descripcion: '' }])}>+ Agregar perfil</button>
          <div className="calc-grid"><Campo etiqueta="Desperdicio de corte (%)" valor={despP} onCambio={setDespP} corto ayuda="Vacío = 0 %" /></div>
          <button type="button" className="boton primario" disabled={cP.ocupado} onClick={() => void cP.correr(cuerpoP())}>Calcular</button>
          {pie(cP)}
        </>
      )}
      {modo === 'madera' && (
        <>
          <p className="tenue">Volumen = metros lineales × ancho × espesor. 1 pie tablar = 144 pulg³ = 0,002360 m³. Usa las medidas reales de la pieza, no las nominales.</p>
          <div className="calc-grid">
            <Campo etiqueta="Ancho (cm)" valor={ancho} onCambio={setAncho} corto />
            <Campo etiqueta="Espesor (cm)" valor={esp} onCambio={setEsp} corto />
            {!porPiezas && <Campo etiqueta={`Metros lineales por ${item.unidad || 'unidad'}`} valor={ml} onCambio={setMl} corto />}
            {porPiezas && <Campo etiqueta="Piezas por unidad" valor={piezas} onCambio={setPiezas} corto />}
            {porPiezas && <Campo etiqueta="Largo de cada pieza (m)" valor={largo} onCambio={setLargo} corto />}
            <Campo etiqueta="Desperdicio (%)" valor={despM} onCambio={setDespM} corto />
            <Campo etiqueta="Nombre" valor={descM} onCambio={setDescM} area />
          </div>
          <label className="calc-check"><input type="checkbox" checked={porPiezas} onChange={(e) => setPorPiezas(e.target.checked)} />Tengo piezas y largo, no los metros lineales</label>
          <button type="button" className="boton primario" disabled={cM.ocupado} onClick={() => void cM.correr(cuerpoM())}>Calcular</button>
          {pie(cM)}
        </>
      )}
    </section>
  );
}
