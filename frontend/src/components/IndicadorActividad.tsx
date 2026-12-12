import { useEffect, useRef, useState } from 'react';
import { useActividad } from '../actividad';
import { bajarDeCapaSuperior, subirACapaSuperior } from './CapaAvisos';
import './actividad.css';

const CADA_FRASE_MS = 2400;   // cuánto dura cada frase de espera antes de pasar a la siguiente

/** Barra animada arriba y aviso de espera abajo: «Calculando el cronograma…» con frases que van cambiando mientras la API trabaja,
 *  y «✓ Listo» al terminar. Se monta una sola vez (en main.tsx), se ve igual en pantalla grande y pequeña, y queda por encima de
 *  cualquier ventana abierta. Sirve para todos los botones porque se engancha en un solo lugar (api.ts). */
export function IndicadorActividad() {
  const { fase, texto, pasos, desde } = useActividad();
  const [transcurrido, setTranscurrido] = useState(0);   // milisegundos desde que empezó
  const capa = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (fase !== 'trabajando') { setTranscurrido(0); return; }
    const actualizar = () => setTranscurrido(Date.now() - desde);
    actualizar();
    const t = window.setInterval(actualizar, 400);
    return () => window.clearInterval(t);
  }, [fase, desde]);

  // Por encima de las ventanas que haya abiertas (capa superior del navegador).
  useEffect(() => {
    if (fase !== 'inactivo') subirACapaSuperior(capa.current); else bajarDeCapaSuperior(capa.current);
  }, [fase, texto]);

  const segundos = Math.floor(transcurrido / 1000);
  const indice = pasos.length ? Math.floor(transcurrido / CADA_FRASE_MS) % pasos.length : 0;
  const frase = pasos.length ? pasos[indice] : segundos >= 3 ? 'Esto puede tardar unos segundos' : '';

  return (
    <div ref={capa} className="act-capa" {...({ popover: 'manual' } as object)}>
      <div className={fase === 'trabajando' ? 'act-barra visible' : 'act-barra'} aria-hidden="true"><i /></div>
      <div className="act-region" role="status" aria-live="polite">
        {fase !== 'inactivo' && (
          <div className={fase === 'listo' ? 'act-aviso listo' : 'act-aviso'} key={fase}>
            {fase === 'listo'
              ? <span className="act-icono" aria-hidden="true"><svg viewBox="0 0 20 20"><path d="M4.5 10.5l3.5 3.5 7.5-8" /></svg></span>
              : <span className="act-giro" aria-hidden="true"><i /></span>}
            <span className="act-texto">
              <strong>
                {texto}
                {fase === 'trabajando' && <span className="act-puntos" aria-hidden="true"><i /><i /><i /></span>}
              </strong>
              {fase === 'trabajando' && frase && <small key={frase} className="act-frase">{frase}{segundos >= 4 ? ` · ${segundos} s` : ''}</small>}
            </span>
            {fase === 'trabajando' && <i className="act-progreso" aria-hidden="true" />}
          </div>
        )}
      </div>
    </div>
  );
}
