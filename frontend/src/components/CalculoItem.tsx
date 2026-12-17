import { simbolo } from '../moneda';
import { Monto } from './Monto';
import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { CalculoItemOut } from '../types';

const bs = (t: string | null) => <Monto v={t} />; // en la moneda que ve la persona
const pct = (t: string | null) => (t == null ? '' : `${Number(t).toLocaleString('es-BO', { maximumFractionDigits: 2 })} %`);

/** Cómo se llega del costo directo del ítem a su precio con el modelo de cálculo elegido, paso por paso. */
export function CalculoItem({ itemId, modelo, firma }: { itemId: number; modelo: string; firma: string }) {
  const [datos, setDatos] = useState<CalculoItemOut | null>(null);
  const [error, setError] = useState('');

  // `firma` cambia cuando se edita una línea del ítem: se vuelve a calcular
  useEffect(() => {
    let vigente = true;
    setError('');
    api.edCalculoItem(itemId, modelo).then((d) => { if (vigente) setDatos(d); }).catch((e) => { if (vigente) setError(mensajeDe(e)); });
    return () => { vigente = false; };
  }, [itemId, modelo, firma]);

  if (error) return <p className="mensaje error" role="alert">{error}</p>;
  if (!datos) return <p className="tenue">Calculando…</p>;
  if (!datos.completo || !datos.desglose) {
    return (
      <p className="aviso-rango" role="status">
        No se puede calcular el precio con «{datos.modelo_nombre}»: al ítem le faltan cantidades o precios. No se inventa ningún valor.
      </p>
    );
  }
  return (
    <div className="calculo-item">
      <p className="tenue">Cálculo con el modelo <strong>«{datos.modelo_nombre}»</strong>. Los porcentajes del modelo los editas en «Modelos de cálculo».</p>
      <div className="tabla-caja">
        <table className="tabla-apu tabla-calculo">
          <thead><tr><th>Concepto</th><th className="num">%</th><th className="num">Sobre</th><th className="num">Importe ({simbolo()})</th></tr></thead>
          <tbody>
            {datos.desglose.filter((l) => !(l.codigo.endsWith('.directo') && Number(l.valor) === 0)).map((l) => {
              const subtotal = l.codigo.endsWith('.directo');
              return (
                <tr key={l.codigo} className={subtotal ? 'fila-subtotal' : undefined}>
                  <td>{l.etiqueta}</td><td className="num">{pct(l.porcentaje)}</td><td className="num">{l.porcentaje == null ? '' : bs(l.base)}</td><td className="num">{bs(l.valor)}</td>
                </tr>
              );
            })}
          </tbody>
          <tfoot><tr><td colSpan={3}><strong>PRECIO UNITARIO</strong></td><td className="num"><strong>{bs(datos.precio)}</strong></td></tr></tfoot>
        </table>
      </div>
    </div>
  );
}
