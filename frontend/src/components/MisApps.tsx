import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { api, type MisAppsOut } from '../api';
import './misApps.css';

const DETALLE = { rinocost: 'Presupuestos y análisis de precios unitarios.', rinogest: 'Obras, pedidos, almacén, dinero y personal.' };

export default function MisApps({ alCerrar }: { alCerrar: () => void }) {
  const [datos, setDatos] = useState<MisAppsOut | null>(null);
  const [confirmar, setConfirmar] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => { api.misApps().then(setDatos).catch((e) => setError((e as Error).message)); }, []);

  const elegir = async (app: string) => {
    setOcupado(true); setError('');
    try { setDatos(await api.elegirApp(app)); setConfirmar(null); } catch (e) { setError((e as Error).message); }
    setOcupado(false);
  };

  return createPortal(
    <div className="apps-velo">
      <div className="apps-caja" role="dialog" aria-modal="true" aria-label="Mis apps">
        <header><h2>Mis apps</h2><button type="button" onClick={alCerrar}>Cerrar</button></header>
        {!datos && !error && <p>Cargando…</p>}
        {datos && <p>{datos.gratuita ? `Cambios de app gratuita disponibles: ${datos.cambios_restantes}.` : 'Elige tu app gratuita. Después podrás cambiarla una sola vez.'}</p>}
        {datos?.apps.map((a) => (
          <section key={a.app} className={a.gratuita ? 'elegida' : undefined}>
            <h3>{a.nombre}</h3>
            <p>{DETALLE[a.app]}</p>
            {a.gratuita ? <strong>Tu app gratuita</strong>
              : confirmar === a.app ? (
                <div>
                  <p>{datos.gratuita ? `Usarás tu único cambio y ${a.nombre} pasará a ser tu app gratuita.` : `${a.nombre} será tu app gratuita.`}</p>
                  <button type="button" disabled={ocupado} onClick={() => void elegir(a.app)}>Confirmar</button>
                  <button type="button" onClick={() => setConfirmar(null)}>Cancelar</button>
                </div>
              ) : datos.cambios_restantes > 0 || !datos.gratuita
                ? <button type="button" onClick={() => setConfirmar(a.app)}>Elegir como gratuita</button>
                : <span>Disponible con su plan (pronto)</span>}
          </section>
        ))}
        <p><a href="https://casoval.com/apps/">Ver todas mis apps</a></p>
        {error && <p role="alert">{error}</p>}
      </div>
    </div>,
    document.body,
  );
}
