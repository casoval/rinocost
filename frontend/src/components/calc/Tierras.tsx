import { useState } from 'react';
import type { ItemOut, OpcionesExtraOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Resumen, Selector, Supuestos, num, unidadClave, useCalculadora } from './comun';

type Modo = 'equipo' | 'transporte' | 'volumenes';
const ETIQ = { hr: 'hr', m3: 'm³' };

/** Producción de equipos de carga y de transporte (horas de equipo por m³) y conversión entre banco, suelto y compactado. */
export function Tierras({ item, onActualizar, extra }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; extra: OpcionesExtraOut | null }) {
  const [modo, setModo] = useState<Modo>(/transporte|acarreo|retiro|botado/i.test(item.descripcion) ? 'transporte' : /relleno|compact/i.test(item.descripcion) ? 'volumenes' : 'equipo');
  const enM3 = unidadClave(item.unidad) === 'm3';
  const aviso = !enM3 && <p className="mensaje error">Este ítem está en «{item.unidad}»: estas calculadoras son para ítems medidos en m³.</p>;
  const T = extra?.tierras;

  // ---- equipo de carga
  const [cap, setCap] = useState(''); const [ciclo, setCiclo] = useState(''); const [mat, setMat] = useState('suelto'); const [carga, setCarga] = useState('media');
  const [equipo, setEquipo] = useState('Excavadora'); const [oper, setOper] = useState(true); const [jornada, setJornada] = useState('8');
  const cE = useCalculadora('tierras/equipo');
  const cuerpoE = () => ({ capacidad_m3: num(cap) ?? 0, ciclo_min: num(ciclo) ?? 0, material: mat, carga, unidad_item: item.unidad, equipo, operador: oper, horas_jornada: num(jornada) ?? 8 });
  // ---- transporte
  const [capT, setCapT] = useState(''); const [dist, setDist] = useState(''); const [vel, setVel] = useState(''); const [tCarga, setTCarga] = useState(''); const [tDesc, setTDesc] = useState('');
  const [suelo, setSuelo] = useState('tierra_comun'); const [equipoT, setEquipoT] = useState('Volquete'); const [operT, setOperT] = useState(true); const [prodCarga, setProdCarga] = useState('');
  const cT = useCalculadora('tierras/transporte');
  const cuerpoT = () => ({ capacidad_m3: num(capT) ?? 0, distancia_km: num(dist) ?? 0, velocidad_kmh: num(vel) ?? 0, carga_min: num(tCarga) ?? 0, descarga_min: num(tDesc) ?? 0, suelo,
    unidad_item: item.unidad, equipo: equipoT, operador: operT, produccion_carga_m3h: num(prodCarga) });
  // ---- volúmenes
  const [de, setDe] = useState('banco'); const [a, setA] = useState('suelto'); const [sueloV, setSueloV] = useState('tierra_comun'); const [enj, setEnj] = useState(''); const [capV, setCapV] = useState('');
  const cV = useCalculadora('tierras/volumenes');
  const cuerpoV = () => ({ de, a, suelo: sueloV, enjutamiento_pct: num(enj) ?? 0, capacidad_m3: num(capV) });

  const pie = (c: ReturnType<typeof useCalculadora>, cuerpo: () => object) => (
    <>
      {c.error && <p className="mensaje error" role="alert">{c.error}</p>}
      {c.resultado && (<><Resumen r={c.resultado} /><Avisos avisos={c.resultado.avisos} /><Supuestos calc={c} cuerpo={cuerpo} /><AplicarLineas item={item} resultado={c.resultado} onActualizar={onActualizar} etiquetas={ETIQ} /></>)}
    </>
  );
  const suelos = T?.suelos ?? [{ clave: 'tierra_comun', nombre: 'Tierra común' }];

  return (
    <section className="calc-bloque">
      <div className="calc-subtabs" role="tablist">
        {([['equipo', 'Equipo de carga o excavación'], ['transporte', 'Transporte (volquete)'], ['volumenes', 'Banco, suelto y compactado']] as const).map(([k, t]) => (
          <button key={k} type="button" role="tab" aria-selected={modo === k} className={modo === k ? 'activa' : ''} onClick={() => setModo(k)}>{t}</button>
        ))}
      </div>
      {modo === 'equipo' && (
        <>
          <p className="tenue">Producción = eficiencia × capacidad × f × K × 60 ÷ tiempo de ciclo. La capacidad y el ciclo son de TU máquina: la app no los inventa.</p>
          <div className="calc-grid">
            <Campo etiqueta="Capacidad del cucharón (m³)" valor={cap} onCambio={setCap} corto />
            <Campo etiqueta="Tiempo de ciclo (min)" valor={ciclo} onCambio={setCiclo} corto />
            <Selector etiqueta="Material" valor={mat} onCambio={(v) => { setMat(v); cE.reiniciar(); }} opciones={T?.materiales ?? [{ clave: 'suelto', nombre: 'Suelto' }]} />
            <Selector etiqueta="Condición de carga" valor={carga} onCambio={(v) => { setCarga(v); cE.reiniciar(); }} opciones={T?.cargas ?? [{ clave: 'media', nombre: 'Promedio' }]} />
            <Campo etiqueta="Nombre del equipo" valor={equipo} onCambio={setEquipo} area />
            <Campo etiqueta="Horas de la jornada" valor={jornada} onCambio={setJornada} corto />
          </div>
          <label className="calc-check"><input type="checkbox" checked={oper} onChange={(e) => setOper(e.target.checked)} />Agregar también las horas del operador</label>
          {aviso}
          <button type="button" className="boton primario" disabled={cE.ocupado || !enM3} onClick={() => void cE.correr(cuerpoE())}>Calcular</button>
          {pie(cE, cuerpoE)}
        </>
      )}
      {modo === 'transporte' && (
        <>
          <p className="tenue">ciclo = carga + descarga + 2 × distancia ÷ velocidad. Los tiempos, la distancia y la velocidad son de tu obra. El resultado queda en m³ en banco.</p>
          <div className="calc-grid">
            <Campo etiqueta="Capacidad del volquete (m³ sueltos)" valor={capT} onCambio={setCapT} corto />
            <Campo etiqueta="Distancia de ida (km)" valor={dist} onCambio={setDist} corto />
            <Campo etiqueta="Velocidad media (km/h)" valor={vel} onCambio={setVel} corto />
            <Campo etiqueta="Tiempo de carga (min)" valor={tCarga} onCambio={setTCarga} corto />
            <Campo etiqueta="Tiempo de descarga (min)" valor={tDesc} onCambio={setTDesc} corto />
            <Selector etiqueta="Suelo" valor={suelo} onCambio={(v) => { setSuelo(v); cT.reiniciar(); }} opciones={suelos} />
            <Campo etiqueta="Producción del equipo de carga (m³/h)" valor={prodCarga} onCambio={setProdCarga} corto ayuda="Opcional: da cuántos volquetes hacen falta" />
            <Campo etiqueta="Nombre del equipo" valor={equipoT} onCambio={setEquipoT} area />
          </div>
          <label className="calc-check"><input type="checkbox" checked={operT} onChange={(e) => setOperT(e.target.checked)} />Agregar también las horas del chofer</label>
          {aviso}
          <button type="button" className="boton primario" disabled={cT.ocupado || !enM3} onClick={() => void cT.correr(cuerpoT())}>Calcular</button>
          {pie(cT, cuerpoT)}
        </>
      )}
      {modo === 'volumenes' && (
        <>
          <p className="tenue">Cuánto material hay que mover por cada m³ del ítem, según esté medido en banco, suelto o compactado. El abundamiento depende del suelo; el enjutamiento lo das tú según tu compactación.</p>
          <div className="calc-grid">
            <Selector etiqueta="El ítem se mide en" valor={de} onCambio={(v) => { setDe(v); cV.reiniciar(); }} opciones={T?.estados ?? [{ clave: 'banco', nombre: 'Banco' }]} />
            <Selector etiqueta="Necesito el material" valor={a} onCambio={(v) => { setA(v); cV.reiniciar(); }} opciones={T?.estados ?? [{ clave: 'suelto', nombre: 'Suelto' }]} />
            <Selector etiqueta="Suelo" valor={sueloV} onCambio={(v) => { setSueloV(v); cV.reiniciar(); }} opciones={suelos} />
            <Campo etiqueta="Enjutamiento (%)" valor={enj} onCambio={setEnj} corto ayuda="Reducción de volumen al compactar; vacío = 0 %" />
            <Campo etiqueta="Capacidad del volquete (m³)" valor={capV} onCambio={setCapV} corto ayuda="Opcional: da los viajes" />
          </div>
          <button type="button" className="boton primario" disabled={cV.ocupado} onClick={() => void cV.correr(cuerpoV())}>Calcular</button>
          {pie(cV, cuerpoV)}
        </>
      )}
    </section>
  );
}
