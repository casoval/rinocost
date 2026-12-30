import { useEffect, useRef, useState } from 'react';

type Mapa = Record<string, any>;

export function ReajusteDS5775({ id, onCerrar }: { id: number; onCerrar: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [d, setD] = useState<Mapa>({ plazo: '', saldos: {}, precios: {}, litros: {}, diesel: {} });
  const [r, setR] = useState<Mapa | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { ref.current?.showModal(); }, []);

  const enviar = async (excel: boolean) => {
    setError('');
    const res = await fetch(`/api/proyectos/${id}/reajuste?excel=${excel}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
    if (!res.ok) { const j = await res.json().catch(() => ({})); setError(j.detail ?? `Error ${res.status}`); return; }
    if (!excel) { setR(await res.json()); return; }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await res.blob()); a.download = 'reajuste_ds5775.xlsx'; a.click();
    URL.revokeObjectURL(a.href);
  };
  const campo = (valor: string | undefined, poner: (v: string) => void, etiqueta: string, sugerido = '') => (
    <input aria-label={etiqueta} placeholder={sugerido || etiqueta} value={valor ?? ''} inputMode="decimal" style={{ width: 110 }}
           onChange={(e) => { poner(e.target.value); }} />
  );
  const en = (grupo: string, k: string | number, v: any) => setD((x) => ({ ...x, [grupo]: { ...x[grupo], [k]: v } }));
  const precio = (k: string, c: string, v: string) => en('precios', k, { ...d.precios[k], [c]: v });
  const corto = d.plazo !== '' && Number(d.plazo) <= 540;

  return (
    <dialog ref={ref} onClose={onCerrar} style={{ width: 'min(900px, 96vw)', maxHeight: '90vh', background: 'Canvas', color: 'CanvasText' }}>
      <h2>Reajuste de precios (D.S. 5775)</h2>
      <p>El presupuesto contractual no se modifica.</p>
      <p><label><input type="checkbox" checked={!!d.normativa_especifica} onChange={(e) => { setD({ ...d, normativa_especifica: e.target.checked }); setR(null); }} /> Contrato de obra suscrito con normativa específica</label></p>
      {d.normativa_especifica && <p role="status">Contrato con normativa específica (Disposición Adicional Quinta): la entidad puede ajustar según su normativa o aplicar los mecanismos del D.S. 5775. Este cálculo usa los mecanismos del decreto.</p>}
      <label>Plazo inicial (días calendario) {campo(d.plazo, (v) => setD({ ...d, plazo: v }), 'Días')}</label>{' '}
      <button type="button" className="boton" onClick={() => enviar(false)}>Cargar y calcular</button>
      {error && <p role="alert">{error}</p>}
      {r && <>
        <h3>{r.metodo === 'diferencia' ? 'Diferencia de precios (art. 5)' : 'Fórmula polinómica (art. 6), máximo 7 insumos'}</h3>
        <details><summary>Saldo pendiente por ítem</summary>
          {r.items.map((i: Mapa) => <div key={i.id}>{i.numero}. {i.descripcion} (contratado {i.cantidad}) {campo(d.saldos[i.id], (v) => en('saldos', i.id, v === '' ? undefined : v), 'Saldo', i.cantidad)}</div>)}
        </details>
        {r.recursos.map((x: Mapa) => <div key={x.clave}>
          {x.nombre} ({x.unidad}) {campo(d.precios[x.clave]?.base, (v) => precio(x.clave, 'base', v), 'Precio base', x.pv)}
          {campo(d.precios[x.clave]?.actual, (v) => precio(x.clave, 'actual', v), 'Precio actual')}
          {campo(d.precios[x.clave]?.fuente, (v) => precio(x.clave, 'fuente', v), 'Fuente')}
          {corto && x.tipo === 'equipo' && campo(d.litros[x.clave], (v) => en('litros', x.clave, v), `Litros por ${x.unidad}`)}
        </div>)}
        {corto
          ? <p>Diésel Bs/l {campo(d.diesel.base, (v) => en('diesel', 'base', v), 'Base')}{campo(d.diesel.actual, (v) => en('diesel', 'actual', v), 'Actual')}</p>
          : <p>Monto sobre el que se aplica P {campo(d.monto_base, (v) => setD({ ...d, monto_base: v }), 'Monto base', 'Saldo')}</p>}
        <button type="button" className="boton primario" onClick={() => enviar(false)}>Calcular</button>{' '}
        <button type="button" className="boton" onClick={() => enviar(true)}>Descargar Excel</button>
        <h3>Incremento: Bs {r.total}{r.coeficiente && ` (P = ${r.coeficiente})`}</h3>
        {r.filas.map((f: Mapa, n: number) => <div key={n}>{f.nombre}: {f.pv} a {f.pa}, {f.cantidad} {f.monto && `= Bs ${f.monto}`}</div>)}
        <ul>{r.avisos.map((a: string) => <li key={a}>{a}</li>)}</ul>
      </>}
      <button type="button" className="boton" onClick={onCerrar}>Cerrar</button>
    </dialog>
  );
}
