import { useContext, useMemo, useState } from 'react';
import type { ItemOut, ProyectoOut } from '../../types';
import { AplicarLineas, Avisos, Campo, Resumen, num, useCalculadora, RecursoInicial } from './comun';

/** La cantidad de un recurso como factor de otra ya conocida (alambre de amarre por kg de fierro, clavos por m² de encofrado...). El factor lo pones tú. */
export function Razon({ item, onActualizar }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void }) {
  const lineas = useMemo(() => (item.apu?.lineas ?? []).filter((l) => l.cantidad != null), [item.apu]);
  const recurso = useContext(RecursoInicial);
  const [baseId, setBaseId] = useState<string>('');
  const [base, setBase] = useState(''); const [etiqueta, setEtiqueta] = useState('');
  const [factor, setFactor] = useState(''); const [unidad, setUnidad] = useState(recurso?.unidad ?? ''); const [desc, setDesc] = useState(recurso?.descripcion ?? '');
  const [tipo, setTipo] = useState<string>(recurso?.tipo ?? 'material'); const [desp, setDesp] = useState('');
  const calc = useCalculadora('razon');

  const elegirBase = (id: string) => {
    setBaseId(id);
    const l = lineas.find((x) => x.id === Number(id));
    if (l) { setBase(String(Number(l.cantidad))); setEtiqueta(`${l.descripcion} (${l.unidad})`); }
  };
  const cuerpo = () => ({ base_cantidad: num(base) ?? 0, base_etiqueta: etiqueta, factor: num(factor) ?? 0, unidad, descripcion: desc, tipo, desperdicio_pct: num(desp) ?? 0 });

  return (
    <section className="calc-bloque">
      <p className="tenue">Sin valores típicos: el factor lo decides tú (por ejemplo, kg de alambre por kg de fierro). Se aplica sobre la cantidad de otra línea del APU o sobre un número que escribas.</p>
      <div className="calc-grid">
        <label className="calc-campo">
          <span>Tomar la base de la línea</span>
          <select className="mini ancho" value={baseId} onChange={(e) => elegirBase(e.target.value)}>
            <option value="">— escribir la base a mano —</option>
            {lineas.map((l) => <option key={l.id} value={l.id}>{l.descripcion} ({fmtC(l.cantidad)} {l.unidad})</option>)}
          </select>
        </label>
        <Campo etiqueta="Cantidad base" valor={base} onCambio={setBase} corto />
        <Campo etiqueta="Factor (cantidad por unidad de la base)" valor={factor} onCambio={setFactor} corto />
        <Campo etiqueta="Desperdicio (%)" valor={desp} onCambio={setDesp} corto />
      </div>
      <div className="calc-grid">
        <Campo etiqueta="Recurso que resulta" valor={desc} onCambio={setDesc} area />
        <Campo etiqueta="Unidad" valor={unidad} onCambio={setUnidad} corto area />
        <label className="calc-campo"><span>Tipo</span>
          <select className="mini" value={tipo} onChange={(e) => setTipo(e.target.value)}>
            <option value="material">Material</option><option value="mano_obra">Mano de obra</option><option value="equipo">Equipo</option>
          </select>
        </label>
      </div>
      <button type="button" className="boton primario" disabled={calc.ocupado || !desc.trim() || !unidad.trim()} onClick={() => void calc.correr(cuerpo())}>Calcular</button>
      {calc.error && <p className="mensaje error" role="alert">{calc.error}</p>}
      {calc.resultado && (<><Resumen r={calc.resultado} /><Avisos avisos={calc.resultado.avisos} /><AplicarLineas item={item} resultado={calc.resultado} onActualizar={onActualizar} /></>)}
    </section>
  );
}

const fmtC = (v: string | null) => new Intl.NumberFormat('es-BO', { maximumFractionDigits: 3 }).format(Number(v));
