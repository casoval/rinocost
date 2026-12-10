import { useEffect, useState } from 'react';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Chip, RangoBiblioteca, Resumen, Selector, Supuestos, num, useCalculadora } from './comun';

type Modo = 'piezas' | 'muro' | 'lineal';
const ETIQ = { bolsa: 'bolsas', kg: 'kg', m3: 'm³', l: 'l', pza: 'pza', m: 'm' };

/** Piezas modulares (cerámica, placas, calamina), muros de ladrillo y perfiles por separación. Los ítems compuestos suman bloques: pieza + fragua + mortero de asiento. */
export function Piezas({ item, onActualizar, pliego, opciones }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; pliego: DatosPliegoOut | null; opciones: OpcionesCalculoOut | null }) {
  const [modo, setModo] = useState<Modo>(/muro|ladrillo|bloque/i.test(item.descripcion) ? 'muro' : /perfil|list[oó]n|riel/i.test(item.descripcion) ? 'lineal' : 'piezas');
  const dosifPliego = pliego?.dosificaciones[0];
  const espPliego = pliego?.espesores[0];

  // ---- piezas
  const [largo, setLargo] = useState(''); const [ancho, setAncho] = useState(''); const [junta, setJunta] = useState('');
  const [trL, setTrL] = useState(''); const [trA, setTrA] = useState(''); const [coloc, setColoc] = useState('recta'); const [desc, setDesc] = useState('');
  const [espPieza, setEspPieza] = useState(''); const [conAsiento, setConAsiento] = useState(false);
  const [dosifA, setDosifA] = useState(''); const [espA, setEspA] = useState('');
  const cP = useCalculadora('piezas');
  // ---- muro
  const [lM, setLM] = useState(''); const [aM, setAM] = useState(''); const [hM, setHM] = useState(''); const [jM, setJM] = useState('10');
  const [aparejo, setAparejo] = useState('soga'); const [descM, setDescM] = useState(''); const [conMezcla, setConMezcla] = useState(false); const [dosifM, setDosifM] = useState('');
  const cM = useCalculadora('muro');
  // ---- lineal
  const [sep, setSep] = useState(''); const [dirs, setDirs] = useState('1'); const [largoP, setLargoP] = useState(''); const [despL, setDespL] = useState(''); const [descL, setDescL] = useState('');
  const cL = useCalculadora('lineal');

  useEffect(() => {
    if (dosifPliego) { setDosifA((v) => v || dosifPliego.valor); setDosifM((v) => v || dosifPliego.valor); }
    if (espPliego) setEspA((v) => v || espPliego.metros);
  }, [dosifPliego, espPliego]);

  const cuerpoP = () => ({
    largo_mm: num(largo) ?? 0, ancho_mm: num(ancho) ?? 0, junta_mm: num(junta) ?? 0, traslape_largo_mm: num(trL) ?? 0, traslape_ancho_mm: num(trA) ?? 0,
    descripcion: desc || 'Pieza', colocacion: coloc, espesor_pieza_mm: num(espPieza),
    asiento: conAsiento ? { dosificacion: dosifA, espesor_m: num(espA) ?? 0 } : undefined,
  });
  const cuerpoM = () => ({
    largo_mm: num(lM) ?? 0, ancho_mm: num(aM) ?? 0, alto_mm: num(hM) ?? 0, junta_mm: num(jM) ?? 0, aparejo, descripcion: descM || 'Ladrillo',
    mezcla: conMezcla ? { dosificacion: dosifM, cemento_minimo_kg_m3: pliego?.cemento_minimo ? Number(pliego.cemento_minimo.kg_m3) : undefined } : undefined,
  });
  const cuerpoL = () => ({ separacion_m: num(sep) ?? 0, direcciones: Number(dirs), largo_pieza_m: num(largoP), desperdicio_pct: num(despL) ?? 0, descripcion: descL || 'Perfil' });

  const pie = (c: ReturnType<typeof useCalculadora>, cuerpo: () => object) => (
    <>
      {c.error && <p className="mensaje error" role="alert">{c.error}</p>}
      {c.resultado && (
        <>
          <Resumen r={c.resultado} /><Avisos avisos={c.resultado.avisos} />
          <Supuestos calc={c} cuerpo={cuerpo} />
          <AplicarLineas item={item} resultado={c.resultado} onActualizar={onActualizar} etiquetas={ETIQ} />
        </>
      )}
    </>
  );

  return (
    <section className="calc-bloque">
      <div className="calc-subtabs" role="tablist">
        {([['piezas', 'Piezas, placas y cubiertas'], ['muro', 'Muro de ladrillo o bloque'], ['lineal', 'Perfiles por separación']] as const).map(([k, t]) => (
          <button key={k} type="button" role="tab" aria-selected={modo === k} className={modo === k ? 'activa' : ''} onClick={() => setModo(k)}>{t}</button>
        ))}
      </div>

      {modo === 'piezas' && (
        <>
          <p className="tenue">Piezas por m² = 1 ÷ [(largo + junta − traslape) × (ancho + junta − traslape)]. Para calamina o teja usa el traslape en vez de la junta.</p>
          <div className="calc-grid">
            <Campo etiqueta="Largo de la pieza (mm)" valor={largo} onCambio={setLargo} corto />
            <Campo etiqueta="Ancho (mm)" valor={ancho} onCambio={setAncho} corto />
            <Campo etiqueta="Junta (mm)" valor={junta} onCambio={setJunta} corto ayuda="Vacío = 0 (sin junta)" />
            <Selector etiqueta="Colocación" valor={coloc} onCambio={(v) => { setColoc(v); cP.reiniciar(); }} opciones={opciones?.colocacion ?? [{ clave: 'recta', nombre: 'Colocación recta' }]} />
            <Campo etiqueta="Nombre de la pieza" valor={desc} onCambio={setDesc} area />
          </div>
          <details className="calc-ref">
            <summary>Traslape (calamina, teja) y fragua</summary>
            <div className="calc-grid">
              <Campo etiqueta="Traslape en el largo (mm)" valor={trL} onCambio={setTrL} corto />
              <Campo etiqueta="Traslape en el ancho (mm)" valor={trA} onCambio={setTrA} corto />
              <Campo etiqueta="Espesor de la pieza (mm)" valor={espPieza} onCambio={setEspPieza} corto ayuda="Con él se calcula la fragua; necesita junta" />
            </div>
          </details>
          <label className="calc-check"><input type="checkbox" checked={conAsiento} onChange={(e) => { setConAsiento(e.target.checked); cP.reiniciar(); }} />Calcular también el mortero de asiento (cemento y arena)</label>
          {conAsiento && (
            <div className="calc-grid">
              <Campo etiqueta="Dosificación del asiento" valor={dosifA} onCambio={setDosifA} corto chip={dosifPliego && dosifA === dosifPliego.valor && <Chip origen="pliego" pagina={dosifPliego.pagina} />} />
              <Campo etiqueta="Espesor del asiento (m)" valor={espA} onCambio={setEspA} corto chip={espPliego && espA === espPliego.metros && <Chip origen="pliego" pagina={espPliego.pagina} />} />
            </div>
          )}
          <button type="button" className="boton primario" disabled={cP.ocupado} onClick={() => void cP.correr(cuerpoP())}>Calcular</button>
          {pie(cP, cuerpoP)}
        </>
      )}

      {modo === 'muro' && (
        <>
          <p className="tenue">Ladrillos por m² = 1 ÷ [(cara 1 + junta) × (cara 2 + junta)]; mortero = espesor del muro − ladrillos × volumen de un ladrillo. Medidas del ladrillo: largo × ancho × alto.</p>
          <div className="calc-grid">
            <Campo etiqueta="Largo (mm)" valor={lM} onCambio={setLM} corto />
            <Campo etiqueta="Ancho (mm)" valor={aM} onCambio={setAM} corto />
            <Campo etiqueta="Alto (mm)" valor={hM} onCambio={setHM} corto />
            <Campo etiqueta="Junta (mm)" valor={jM} onCambio={setJM} corto />
            <Selector etiqueta="Aparejo" valor={aparejo} onCambio={setAparejo} opciones={opciones?.aparejo ?? [{ clave: 'soga', nombre: 'Soga' }]} />
            <Campo etiqueta="Nombre del ladrillo" valor={descM} onCambio={setDescM} area />
          </div>
          <label className="calc-check"><input type="checkbox" checked={conMezcla} onChange={(e) => { setConMezcla(e.target.checked); cM.reiniciar(); }} />Calcular también el cemento y la arena del mortero de junta</label>
          {conMezcla && <div className="calc-grid"><Campo etiqueta="Dosificación del mortero" valor={dosifM} onCambio={setDosifM} corto chip={dosifPliego && dosifM === dosifPliego.valor && <Chip origen="pliego" pagina={dosifPliego.pagina} />} /></div>}
          <RangoBiblioteca consulta="ladrillos_muro" etiqueta="Ladrillos por m² de muro" unidad="pza/m²" dec={1} />
          <button type="button" className="boton primario" disabled={cM.ocupado} onClick={() => void cM.correr(cuerpoM())}>Calcular</button>
          {pie(cM, cuerpoM)}
        </>
      )}

      {modo === 'lineal' && (
        <>
          <p className="tenue">Metros por m² = direcciones ÷ separación. Sirve para perfiles de cielo falso, listones, rieles o enlistonados.</p>
          <div className="calc-grid">
            <Campo etiqueta="Separación (m)" valor={sep} onCambio={setSep} corto />
            <Campo etiqueta="Direcciones (1 o 2)" valor={dirs} onCambio={setDirs} corto />
            <Campo etiqueta="Largo de cada pieza (m)" valor={largoP} onCambio={setLargoP} corto ayuda="Opcional: da también las piezas" />
            <Campo etiqueta="Desperdicio (%)" valor={despL} onCambio={setDespL} corto />
            <Campo etiqueta="Nombre" valor={descL} onCambio={setDescL} area />
          </div>
          <button type="button" className="boton primario" disabled={cL.ocupado} onClick={() => void cL.correr(cuerpoL())}>Calcular</button>
          {pie(cL, cuerpoL)}
        </>
      )}
    </section>
  );
}
