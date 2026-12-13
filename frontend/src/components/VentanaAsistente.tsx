import { useState } from 'react';
import type { ProyectoResumen } from '../types';
import { Asistente } from './Asistente';
import './ia.css';

interface Props {
  proyectos: ProyectoResumen[];
  proyectoActual: number | null;
  onCambio: (proyectoId: number) => void;
}

/** El asistente siempre a mano: un botón flotante que abre el chat (texto, mensaje de voz y llamada) sobre cualquier pantalla. */
export function VentanaAsistente({ proyectos, proyectoActual, onCambio }: Props) {
  const [abierta, setAbierta] = useState(false);
  const [usada, setUsada] = useState(false); // una vez abierta queda montada: cerrar la ventana no borra la conversación

  return (
    <>
      {usada && (
        <div className="ia-ventana" role="dialog" aria-labelledby="t-ventana-ia" hidden={!abierta}
             onKeyDown={(e) => { if (e.key === 'Escape') setAbierta(false); }}>
          <header>
            <h2 id="t-ventana-ia">Asistente</h2>
            <button type="button" className="boton chico" onClick={() => setAbierta(false)} aria-label="Cerrar el asistente">✕</button>
          </header>
          <Asistente compacto proyectos={proyectos} proyectoActual={proyectoActual} onCambio={onCambio} />
        </div>
      )}
      {!abierta && (
        <button type="button" className="ia-burbuja" onClick={() => { setUsada(true); setAbierta(true); }}>✨ Asistente</button>
      )}
    </>
  );
}
