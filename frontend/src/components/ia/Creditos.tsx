import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { MovimientoIa, SaldoIa, UsoIa } from '../../tiposIa';
import { fechaHora } from '../admin/formato';
import { AGENTES, TIPO_MOVIMIENTO, conSigno, creditos, esApartado } from './formatoIa';

/** Saldo, libro de movimientos y detalle de cada consulta: qué se gastó, en qué y con qué modelo. */
export function Creditos({ saldo, version }: { saldo: SaldoIa | null; version: number }) {
  const [movs, setMovs] = useState<MovimientoIa[] | null>(null);
  const [usos, setUsos] = useState<UsoIa[] | null>(null);
  const [apartados, setApartados] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let vivo = true;
    Promise.all([api.iaMovimientos(200), api.iaUso(100)])
      .then(([m, u]) => { if (vivo) { setMovs(m); setUsos(u); setError(''); } })
      .catch((e) => { if (vivo) setError(mensajeDe(e)); });
    return () => { vivo = false; };
  }, [version]);

  const visibles = (movs ?? []).filter((m) => apartados || !esApartado(m.tipo));
  return (
    <div className="ia-creditos">
      <div className="ia-saldo-grande">
        <span className="tenue">Tu saldo</span>
        <strong>{saldo ? creditos(saldo.saldo) : '—'}</strong>
        <span className="tenue">créditos</span>
      </div>
      <p className="tenue ia-nota">
        Cada consulta al asistente se cobra según lo que realmente usó. Antes de empezar se aparta un máximo y, al terminar, se cobra lo real y se devuelve el resto:
        si algo falla, no se cobra. Para recargar créditos, por ahora pídelo a la administración.
      </p>
      {error && <p className="mensaje error" role="alert">{error}</p>}

      <h3>Movimientos</h3>
      <label className="adm-check"><input type="checkbox" checked={apartados} onChange={(e) => setApartados(e.target.checked)} /> Mostrar también las reservas y liberaciones de cada consulta</label>
      <div className="tabla-caja">
        <table className="tabla-lista">
          <thead><tr><th>Fecha</th><th>Tipo</th><th className="num">Créditos</th><th className="num">Saldo</th><th>Detalle</th></tr></thead>
          <tbody>
            {visibles.map((m) => (
              <tr key={m.id}>
                <td className="tenue">{fechaHora(m.fecha)}</td><td>{TIPO_MOVIMIENTO[m.tipo] ?? m.tipo}</td>
                <td className={m.creditos > 0 ? 'num ia-mas' : 'num'}>{conSigno(m.creditos)}</td><td className="num">{creditos(m.saldo_despues)}</td>
                <td className="tenue">{m.referencia ?? ''}</td>
              </tr>
            ))}
            {movs && visibles.length === 0 && <tr><td colSpan={5} className="tenue">Todavía no hay movimientos.</td></tr>}
          </tbody>
        </table>
      </div>

      <h3>Consultas</h3>
      <div className="tabla-caja">
        <table className="tabla-lista">
          <thead><tr><th>Fecha</th><th>Agente</th><th>Nivel</th><th className="num">Tokens (entrada / salida)</th><th className="num">Créditos</th><th>Estado</th></tr></thead>
          <tbody>
            {(usos ?? []).map((u) => (
              <tr key={u.id}>
                <td className="tenue">{fechaHora(u.fecha)}</td><td>{AGENTES[u.agente] ?? u.agente}</td><td>{u.nivel}</td>
                <td className="num">{u.tokens_entrada.toLocaleString('es-BO')} / {u.tokens_salida.toLocaleString('es-BO')}</td>
                <td className="num">{creditos(u.creditos)}</td>
                <td>{u.estado === 'ok' ? 'Listo' : u.estado === 'error' ? 'Falló (no se cobró)' : 'En curso'}</td>
              </tr>
            ))}
            {usos && usos.length === 0 && <tr><td colSpan={6} className="tenue">Todavía no has hecho consultas.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
