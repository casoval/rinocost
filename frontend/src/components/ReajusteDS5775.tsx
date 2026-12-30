import { useEffect, useRef, useState } from 'react';
import './reajuste.css';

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
  const campo = (valor: string | undefined, poner: (v: string) => void, etiqueta: string, sugerido = '', texto = false) => (
    <input aria-label={etiqueta} placeholder={sugerido} value={valor ?? ''} inputMode={texto ? 'text' : 'decimal'} onChange={(e) => poner(e.target.value)} />
  );
  const en = (grupo: string, k: string | number, v: any) => setD((x) => ({ ...x, [grupo]: { ...x[grupo], [k]: v } }));
  const precio = (k: string, c: string, v: string) => en('precios', k, { ...d.precios[k], [c]: v });
  const corto = !!r && r.metodo === 'diferencia';
  const bs = (v: string) => Number(v).toLocaleString('es-BO', { minimumFractionDigits: 2 });

  return (
    <dialog ref={ref} onClose={onCerrar} className="reaj" aria-labelledby="reaj-titulo">
      <header>
        <div><h2 id="reaj-titulo">Reajuste de precios, D.S. 5775</h2><p>Calcula el incremento para el contrato modificatorio. Tu presupuesto no cambia.</p></div>
        <button type="button" className="boton" onClick={onCerrar}>Cerrar</button>
      </header>
      {error && <p role="alert" className="reaj-error">{error}</p>}

      <section>
        <h3>1. Datos del contrato</h3>
        <label>Plazo inicial, en días calendario {campo(d.plazo, (v) => { setD({ ...d, plazo: v }); setR(null); }, 'Plazo inicial', 'Ej. 365')}</label>
        {d.plazo !== '' && <p className="reaj-nota">{Number(d.plazo) <= 540 ? 'Hasta 540 días: diferencia de precios (art. 5).' : 'Más de 540 días: fórmula polinómica (art. 6).'}</p>}
        <label><input type="checkbox" checked={!!d.normativa_especifica} onChange={(e) => { setD({ ...d, normativa_especifica: e.target.checked }); setR(null); }} /> Contrato con normativa específica</label>
        {d.normativa_especifica && <p role="status" className="reaj-aviso">Por la Disposición Adicional Quinta, la entidad puede ajustar según su normativa o usar el D.S. 5775. Este cálculo usa el decreto.</p>}
        {!r && <p><button type="button" className="boton primario" disabled={!d.plazo} onClick={() => enviar(false)}>Continuar</button></p>}
      </section>

      {r && <>
        <section>
          <h3>2. Precios nuevos</h3>
          <p className="reaj-nota">Llena el precio actual solo de los insumos que quieras reajustar{corto ? '' : ' (máximo 7)'}. El precio base ya viene de tu presupuesto. Usa el INE o, si no publica el dato, una proforma.</p>
          <div className="reaj-tabla"><table>
            <thead><tr><th>Insumo</th><th>Precio base</th><th>Precio actual</th><th>Fuente</th>{corto && <th>Diésel (litros por unidad)</th>}</tr></thead>
            <tbody>{r.recursos.map((x: Mapa) => <tr key={x.clave}>
              <td>{x.nombre} <small>({x.unidad})</small></td>
              <td>{campo(d.precios[x.clave]?.base, (v) => precio(x.clave, 'base', v), `Precio base de ${x.nombre}`, x.pv)}</td>
              <td>{campo(d.precios[x.clave]?.actual, (v) => precio(x.clave, 'actual', v), `Precio actual de ${x.nombre}`)}</td>
              <td>{campo(d.precios[x.clave]?.fuente, (v) => precio(x.clave, 'fuente', v), `Fuente de ${x.nombre}`, 'INE o proforma', true)}</td>
              {corto && <td>{x.tipo === 'equipo' && campo(d.litros[x.clave], (v) => en('litros', x.clave, v), `Litros de diésel de ${x.nombre}`)}</td>}
            </tr>)}</tbody>
          </table></div>
          {corto
            ? <p className="reaj-fila">Precio del diésel (Bs por litro): base {campo(d.diesel.base, (v) => en('diesel', 'base', v), 'Diésel base')} actual {campo(d.diesel.actual, (v) => en('diesel', 'actual', v), 'Diésel actual')}</p>
            : <p className="reaj-fila">Monto sobre el que se aplica P {campo(d.monto_base, (v) => setD({ ...d, monto_base: v }), 'Monto base', 'Saldo')}</p>}
        </section>

        <section>
          <h3>3. Saldo pendiente de obra</h3>
          <p className="reaj-nota">Escribe cuánto falta ejecutar de cada ítem. Si dejas una casilla vacía, se toma toda la cantidad contratada.</p>
          <div className="reaj-tabla"><table>
            <thead><tr><th>Ítem</th><th>Contratado</th><th>Falta ejecutar</th></tr></thead>
            <tbody>{r.items.map((i: Mapa) => <tr key={i.id}><td>{i.numero}. {i.descripcion}</td><td>{i.cantidad}</td>
              <td>{campo(d.saldos[i.id], (v) => en('saldos', i.id, v === '' ? undefined : v), `Saldo del ítem ${i.numero}`, i.cantidad)}</td></tr>)}</tbody>
          </table></div>
        </section>

        <section>
          <h3>4. Resultado</h3>
          <p><button type="button" className="boton primario" onClick={() => enviar(false)}>Calcular incremento</button>{' '}
             <button type="button" className="boton" onClick={() => enviar(true)}>Descargar Excel</button></p>
          <p className="reaj-total">Bs {bs(r.total)}<small>incremento del último cálculo{r.coeficiente && `, P = ${r.coeficiente}`}</small></p>
          {r.filas.length === 0
            ? <p className="reaj-nota">Todavía no hay precios nuevos. Complétalos en el paso 2 y calcula.</p>
            : <div className="reaj-tabla"><table>
                <thead><tr><th>Insumo</th><th>Base</th><th>Actual</th><th>Cantidad o peso</th><th>Bs</th></tr></thead>
                <tbody>{r.filas.map((f: Mapa, n: number) => <tr key={n}><td>{f.nombre}</td><td>{f.pv}</td><td>{f.pa}</td><td>{f.cantidad}</td><td>{f.monto && bs(f.monto)}</td></tr>)}</tbody>
              </table></div>}
          {r.avisos.length > 0 && <ul className="reaj-aviso">{r.avisos.map((a: string) => <li key={a}>{a}</li>)}</ul>}
        </section>
      </>}
    </dialog>
  );
}
