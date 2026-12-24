import { simbolo } from '../../moneda';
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
  const vinculos = lineas.filter((l) => l.op === 'vincular_apu').length;
  const rendimientos = lineas.filter((l) => l.op === 'editar_rendimiento').length;
  const precios = lineas.filter((l) => l.op === 'fijar_precio_recurso').length;
  const borradores = lineas.filter((l) => l.op === 'redactar_especificacion').length;
  const modelos = lineas.filter((l) => l.op === 'aplicar_modelo_calculo').length;
  const enlacesBim = lineas.filter((l) => l.op === 'crear_vinculo_bim').length;
  const items = lineas.filter((l) => !['crear_modulo', 'vincular_apu', 'editar_rendimiento', 'fijar_precio_recurso', 'redactar_especificacion', 'aplicar_modelo_calculo', 'crear_vinculo_bim', 'aplicar_ajuste'].includes(l.op)).length;
  const ajustes = lineas.filter((l) => l.op === 'aplicar_ajuste').length;
  const soloOp = (op: string) => lineas.length > 0 && lineas.every((l) => l.op === op);
  const resumen = [
    items > 0 && `${items} ${items === 1 ? 'ítem' : 'ítems'}`,
    vinculos > 0 && `${vinculos} APU por vincular`,
    rendimientos > 0 && `${rendimientos} ${rendimientos === 1 ? 'rendimiento' : 'rendimientos'}`,
    precios > 0 && `${precios} ${precios === 1 ? 'precio' : 'precios'}`,
    borradores > 0 && `${borradores} ${borradores === 1 ? 'borrador' : 'borradores'}`,
    modelos > 0 && 'cambio de modelo de cálculo',
    ajustes > 0 && 'ajuste del presupuesto',
    enlacesBim > 0 && `${enlacesBim} ${enlacesBim === 1 ? 'vínculo BIM' : 'vínculos BIM'}`,
  ].filter(Boolean).join(' · ');
  const cambioTotal = p.vista_previa?.cambio_total;
  const sinPrecio = lineas.filter((l) => (l.op === 'agregar_item' || (l.op === 'agregar_desde_biblioteca' && l.precio_unitario == null))).length;
  return (
    <article className={`ia-prop ia-prop-${p.estado}`} aria-label={`Propuesta: ${p.titulo}`}>
      <header>
        <div>
          <strong>{p.titulo}</strong>
          <small className="tenue"> · {resumen}{sinPrecio > 0 ? ` · ${sinPrecio} sin precio` : ''}</small>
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
                      <small key={campo} className="tenue ia-prop-nota">{campo}: {campo === 'precio del ítem' ? bs(c.antes) : (c.antes ?? '—')} → <strong>{campo === 'precio del ítem' ? bs(c.despues) : (c.despues ?? '—')}</strong></small>
                    ))}
                  </td>
                  <td>{l.cantidad ?? '—'}{l.unidad ? ` ${l.unidad}` : ''}</td>
                  <td className="der">{l.precio_unitario ? bs(l.precio_unitario) : '—'}</td>
                  <td className="der">{l.total ? bs(l.total) : '—'}</td>
                </tr>
              ))}
            </tbody>
            {(p.vista_previa?.total_estimado || cambioTotal) && (
              <tfoot>
                {p.vista_previa?.total_estimado && <tr><th scope="row" colSpan={3}>Total de lo que trae precio ({simbolo()})</th><td className="der"><strong>{bs(p.vista_previa.total_estimado)}</strong></td></tr>}
                {cambioTotal && <tr><th scope="row" colSpan={3}>Cambio en el total del presupuesto ({simbolo()})</th><td className="der"><strong>{Number(cambioTotal) > 0 ? '+' : ''}{bs(cambioTotal)}</strong></td></tr>}
              </tfoot>
            )}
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
            <button type="button" className="boton primario" disabled={ocupado} onClick={() => onAplicar(p)}>{soloOp('redactar_especificacion') ? 'Aplicar los borradores' : soloOp('aplicar_modelo_calculo') ? 'Aplicar el modelo' : soloOp('crear_vinculo_bim') ? 'Aplicar los vínculos' : soloOp('aplicar_ajuste') ? 'Aplicar el ajuste' : 'Aplicar al presupuesto'}</button>
            <button type="button" className="boton" disabled={ocupado} onClick={() => onRechazar(p)}>Rechazar</button>
            <small className="tenue">Hasta que la apliques, no cambia nada.</small>
          </>
        )}
        {p.estado === 'aplicada' && <button type="button" className="boton" disabled={ocupado} onClick={() => onDeshacer(p)}>Deshacer</button>}
      </footer>
    </article>
  );
}
