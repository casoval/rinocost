import { useState } from 'react';
import type { PropuestaIa } from '../../tiposIa';
import { ESTADO_PROPUESTA, OP_PROPUESTA, bs } from './formatoIa';

interface Props {
  propuesta: PropuestaIa;
  ocupado: boolean;
  onAplicar: (p: PropuestaIa) => void;
  onRechazar: (p: PropuestaIa) => void;
  onDeshacer: (p: PropuestaIa) => void;
}

/** Una propuesta de la IA con su vista previa. La persona decide: aplicar, rechazar o (si ya se aplicó) deshacer. Todo texto se dibuja como texto, nunca como HTML. */
export function PropuestaTarjeta({ propuesta: p, ocupado, onAplicar, onRechazar, onDeshacer }: Props) {
  const [abierta, setAbierta] = useState(p.estado === 'pendiente');
  const lineas = p.vista_previa?.lineas ?? [];
  const items = lineas.filter((l) => l.op !== 'crear_modulo').length;
  const sinPrecio = lineas.filter((l) => (l.op === 'agregar_item' || (l.op === 'agregar_desde_biblioteca' && l.precio_unitario == null))).length;
  return (
    <article className={`ia-prop ia-prop-${p.estado}`} aria-label={`Propuesta: ${p.titulo}`}>
      <header>
        <div>
          <strong>{p.titulo}</strong>
          <small className="tenue"> · {items} {items === 1 ? 'ítem' : 'ítems'}{sinPrecio > 0 ? ` · ${sinPrecio} sin precio` : ''}</small>
        </div>
        <span className={`ia-prop-estado ${p.estado}`}>{ESTADO_PROPUESTA[p.estado] ?? p.estado}</span>
      </header>

      <button type="button" className="enlace ia-prop-ver" aria-expanded={abierta} onClick={() => setAbierta((v) => !v)}>{abierta ? 'Ocultar el detalle' : 'Ver el detalle'}</button>
      {abierta && (
        <div className="ia-prop-detalle">
          <table>
            <thead><tr><th scope="col">Qué hará</th><th scope="col">Cant.</th><th scope="col" className="der">P. unitario</th><th scope="col" className="der">Total</th></tr></thead>
            <tbody>
              {lineas.map((l, i) => (
                <tr key={i} className={l.op === 'crear_modulo' ? 'ia-prop-modulo' : undefined}>
                  <td>
                    <span className="ia-prop-op">{OP_PROPUESTA[l.op] ?? l.op}</span> {l.texto}
                    {l.modulo && <small className="tenue"> — en «{l.modulo}»</small>}
                    {l.nota && <small className="tenue ia-prop-nota">{l.nota}</small>}
                    {l.cambios && Object.entries(l.cambios).map(([campo, c]) => (
                      <small key={campo} className="tenue ia-prop-nota">{campo}: {c.antes ?? '—'} → <strong>{c.despues ?? '—'}</strong></small>
                    ))}
                  </td>
                  <td>{l.cantidad ?? '—'}{l.unidad ? ` ${l.unidad}` : ''}</td>
                  <td className="der">{l.precio_unitario ? bs(l.precio_unitario) : '—'}</td>
                  <td className="der">{l.total ? bs(l.total) : '—'}</td>
                </tr>
              ))}
            </tbody>
            {p.vista_previa?.total_estimado && <tfoot><tr><th scope="row" colSpan={3}>Total de lo que trae precio (Bs)</th><td className="der"><strong>{bs(p.vista_previa.total_estimado)}</strong></td></tr></tfoot>}
          </table>
          {p.vista_previa?.aviso && <p className="tenue ia-prop-aviso">{p.vista_previa.aviso}</p>}
        </div>
      )}

      {p.resultado?.error && <p className="mensaje error" role="alert">No se pudo aplicar: {p.resultado.error}. No se cambió nada.</p>}
      {p.estado === 'deshecha' && p.resultado && (
        <div className="ia-prop-resultado" role="status">
          <p>Se deshicieron {p.resultado.revertidos ?? 0} cambios.</p>
          {(p.resultado.conservados ?? []).length > 0 && <ul>{p.resultado.conservados!.map((c, i) => <li key={i}>{c}</li>)}</ul>}
        </div>
      )}

      <footer>
        {p.estado === 'pendiente' && (
          <>
            <button type="button" className="boton primario" disabled={ocupado} onClick={() => onAplicar(p)}>Aplicar al presupuesto</button>
            <button type="button" className="boton" disabled={ocupado} onClick={() => onRechazar(p)}>Rechazar</button>
            <small className="tenue">Hasta que la apliques, no cambia nada.</small>
          </>
        )}
        {p.estado === 'aplicada' && <button type="button" className="boton" disabled={ocupado} onClick={() => onDeshacer(p)}>Deshacer</button>}
      </footer>
    </article>
  );
}
