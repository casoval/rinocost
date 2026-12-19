import type { CotizacionOut, PlanOferta } from '../tiposAdmin';
import { bs, textoMeses } from './admin/formato';
import { creditos } from './ia/formatoIa';
import { IconoAsistente } from './ia/IconoAsistente';

/** Separa lo que se ofrece: los planes de la cuenta y los complementos de IA (se contratan aparte). */
/** «55» si es entero, «57,50» si no: los créditos de un plan mensual no necesitan los decimales del libro. */
export const creditosMes = (n: number) => (Number.isInteger(n) ? n.toLocaleString('es-BO') : creditos(n));

export const separarPlanes = (planes: PlanOferta[]) => ({ base: planes.filter((p) => p.tipo !== 'ia'), complementos: planes.filter((p) => p.tipo === 'ia') });

const opcion = (p: PlanOferta, meses: number): CotizacionOut | undefined => p.opciones.find((o) => o.meses === meses);

/** Créditos que rinde cada boliviano del precio mensual (los complementos grandes dan más por Bs). */
export const creditosPorBs = (p: Pick<PlanOferta, 'creditos_mensuales' | 'precio_mensual'>) => (p.precio_mensual > 0 ? p.creditos_mensuales / p.precio_mensual : 0);

const Si = () => (
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="mp-si"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
);

/** Complementos de IA: se contratan sobre cualquier plan, incluso el gratis, y entregan créditos cada mes. */
export function ComplementoIa({ planes, meses, onElegir }: { planes: PlanOferta[]; meses: number; onElegir: (p: PlanOferta) => void }) {
  if (planes.length === 0) return null;
  const mayor = Math.max(...planes.map((p) => p.creditos_mensuales));
  const mejorValor = planes.length > 1 ? planes.reduce((a, b) => (creditosPorBs(b) > creditosPorBs(a) ? b : a)) : null;  // el que rinde más créditos por cada Bs
  return (
    <section className="mp-ia" aria-label="Complemento de IA">
      <div className="mp-ia-cab">
        <span className="ia-avatar grande" aria-hidden="true"><IconoAsistente tam={30} /></span>
        <div>
          <h3>Agrega IA a tu cuenta</h3>
          <p>El complemento de IA se contrata aparte y sirve con cualquier plan, también con el gratis. Te entrega créditos al empezar cada mes para usar el asistente y los agentes; antes de cada consulta ves cuánto cuesta.</p>
          <ul className="mp-ia-notas">
            <li>Se contrata aparte</li>
            <li>Créditos cada mes</li>
            <li>Los créditos no vencen</li>
          </ul>
        </div>
      </div>
      <div className="mp-planes mp-ia-planes">
        {planes.map((p) => {
          const o = opcion(p, meses);
          const destacado = mejorValor?.id === p.id && !p.es_actual;
          return (
            <article key={p.id} className={['mp-plan', 'mp-ia-plan', p.es_actual && 'actual', destacado && 'valor'].filter(Boolean).join(' ')} aria-label={`Complemento ${p.nombre}`}>
              {p.es_actual && <span className="mp-cinta">Tu complemento</span>}
              {destacado && <span className="mp-cinta rec">Mejor valor</span>}
              <h4>{p.nombre}</h4>
              {p.descripcion && <p className="tenue mp-desc">{p.descripcion}</p>}
              <div className="mp-ia-cred">
                <strong>{creditosMes(p.creditos_mensuales)} créditos</strong>
                <span>de IA cada mes</span>
                <div className="mp-ia-barra" aria-hidden="true"><span style={{ width: `${mayor > 0 ? Math.max(8, Math.round((p.creditos_mensuales / mayor) * 100)) : 0}%` }} /></div>
              </div>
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
                <li><Si /><span>Unos {creditosPorBs(p).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} créditos por cada Bs</span></li>
                <li><Si /><span>Asistente y agentes: presupuesto, APU, cronograma…</span></li>
                <li><Si /><span>Los créditos no vencen</span></li>
              </ul>
              <button type="button" className={p.es_actual ? 'boton' : 'boton primario'} onClick={() => onElegir(p)}>{p.es_actual ? 'Renovar' : 'Elegir este complemento'}</button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
