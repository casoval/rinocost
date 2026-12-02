import { useEffect, useState } from 'react';
import { useActividad } from '../actividad';
import './actividad.css';

/** Barra animada arriba de la pantalla y aviso flotante abajo: «Calculando…» mientras la API trabaja y «✓ Listo» al terminar.
 *  Se monta una sola vez (en App) y sirve para todos los botones. */
export function IndicadorActividad() {
  const { fase, texto, desde } = useActividad();
  const [segundos, setSegundos] = useState(0);

  useEffect(() => {
    if (fase !== 'trabajando') { setSegundos(0); return; }
    const t = window.setInterval(() => setSegundos(Math.floor((Date.now() - desde) / 1000)), 500);
    return () => window.clearInterval(t);
  }, [fase, desde]);

  return (
    <>
      <div className={fase === 'trabajando' ? 'act-barra visible' : 'act-barra'} aria-hidden="true"><i /></div>
      <div className="act-region" role="status" aria-live="polite">
        {fase !== 'inactivo' && (
          <div className={fase === 'listo' ? 'act-aviso listo' : 'act-aviso'} key={fase}>
            {fase === 'listo'
              ? <span className="act-icono" aria-hidden="true"><svg viewBox="0 0 20 20"><path d="M4.5 10.5l3.5 3.5 7.5-8" /></svg></span>
              : <span className="act-giro" aria-hidden="true" />}
            <span className="act-texto">
              <strong>{fase === 'listo' ? texto : `${texto}…`}</strong>
              {fase === 'trabajando' && segundos >= 3 && <small>Esto puede tardar unos segundos · {segundos} s</small>}
            </span>
          </div>
        )}
      </div>
    </>
  );
}
