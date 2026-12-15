import type { CotizacionOut, PlanOferta } from '../tiposAdmin';
import { bs, textoMeses } from './admin/formato';
import { creditos } from './ia/formatoIa';

/** Separa lo que se ofrece: los planes de la cuenta y los complementos de IA (se contratan aparte). */
/** «55» si es entero, «57,50» si no: los créditos de un plan mensual no necesitan los decimales del libro. */
export const creditosMes = (n: number) => (Number.isInteger(n) ? n.toLocaleString('es-BO') : creditos(n));

export const separarPlanes = (planes: PlanOferta[]) => ({ base: planes.filter((p) => p.tipo !== 'ia'), complementos: planes.filter((p) => p.tipo === 'ia') });

const opcion = (p: PlanOferta, meses: number): CotizacionOut | undefined => p.opciones.find((o) => o.meses === meses);

/** Créditos que rinde cada boliviano del precio mensual (los complementos grandes dan más por Bs). */
export const creditosPorBs = (p: Pick<PlanOferta, 'creditos_mensuales' | 'precio_mensual'>) => (p.precio_mensual > 0 ? p.creditos_mensuales / p.precio_mensual : 0);

/** Complementos de IA: se contratan sobre cualquier plan, incluso el gratis, y entregan créditos cada mes. */
export function ComplementoIa({ planes, meses, onElegir }: { planes: PlanOferta[]; meses: number; onElegir: (p: PlanOferta) => void }) {
  if (planes.length === 0) return null;
  return (
    <section className="mp-ia" aria-label="Complemento de IA">
      <div className="mp-cab">
        <h3>Agrega IA a tu cuenta</h3>
      </div>
      <p className="tenue">El complemento de IA se contrata aparte y sirve con cualquier plan, también con el gratis. Te entrega créditos al empezar cada mes para usar el asistente y los agentes; antes de cada consulta ves cuánto cuesta. Los créditos no vencen.</p>
      <div className="mp-planes">
        {planes.map((p) => {
          const o = opcion(p, meses);
          return (
            <article key={p.id} className={['mp-plan', p.es_actual && 'actual'].filter(Boolean).join(' ')} aria-label={`Complemento ${p.nombre}`}>
              {p.es_actual && <span className="mp-cinta">Tu complemento</span>}
              <h4>{p.nombre}</h4>
              {p.descripcion && <p className="tenue mp-desc">{p.descripcion}</p>}
              <div className="mp-precio">
                {o ? (
                  <>
                    <strong>{bs(o.total / meses)}</strong><small> / mes</small>
                    <div className="mp-total">{o.ahorro > 0 && <s>{bs(o.lista)}</s>} <b>{bs(o.total)}</b> por {textoMeses(meses)}</div>
                    {o.ahorro > 0 && <span className="mp-ahorro">Ahorras {bs(o.ahorro)}{o.promocion ? ` · ${o.promocion}` : ''}</span>}
                  </>
                ) : <><strong>{bs(p.precio_mensual)}</strong><small> / mes</small></>}
              </div>
              <ul className="mp-lista">
                <li><span className="mp-si" aria-hidden="true">✓</span> <strong>{creditosMes(p.creditos_mensuales)} créditos</strong> de IA cada mes</li>
                <li><span className="mp-si" aria-hidden="true">✓</span> Unos {creditosPorBs(p).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} créditos por cada Bs</li>
                <li><span className="mp-si" aria-hidden="true">✓</span> Asistente y agentes: presupuesto, APU, cronograma…</li>
              </ul>
              <button type="button" className={p.es_actual ? 'boton' : 'boton primario'} onClick={() => onElegir(p)}>{p.es_actual ? 'Renovar' : 'Elegir este complemento'}</button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
