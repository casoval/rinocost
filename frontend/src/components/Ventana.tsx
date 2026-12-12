import { useEffect, useRef, type ReactNode } from 'react';

interface Props {
  titulo: string;
  posicion?: string;
  onCerrar: () => void;
  onAnterior?: () => void;
  onSiguiente?: () => void;
  /** Muestra «← Anterior / Siguiente →» (para recorrer una lista). */
  navegar?: boolean;
  /** Si devuelve false, no se cierra (p. ej. «hay cambios sin guardar»). Vale para Esc, el fondo y el botón.
   *  Puede devolver una promesa: así se puede preguntar con el cuadro de la app (`confirmar`) en vez del del navegador. */
  confirmarCierre?: () => boolean | Promise<boolean>;
  /** Clase extra para el tamaño (p. ej. «ancha»). */
  clase?: string;
  /** Barra fija al pie (botones de guardar). */
  pie?: ReactNode;
  children: ReactNode;
}

/** Ventana por encima de la pantalla (elemento <dialog> nativo: Esc la cierra y el foco queda dentro). */
export function Ventana({ titulo, posicion = '', onCerrar, onAnterior, onSiguiente, navegar = true, confirmarCierre, clase, pie, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    // Solo se abre. NO se cierra en la limpieza: con StrictMode React ejecuta el efecto, la limpieza y el efecto otra vez, y
    // d.close() dispara el evento «close» (onClose → onCerrar) que cerraba la ventana en cuanto se abría. Al desmontarse,
    // el <dialog> sale del documento y el navegador libera el modo modal solo.
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  const pedirCierre = async () => {
    if (!confirmarCierre) { onCerrar(); return; }
    if (await confirmarCierre()) onCerrar();
  };
  return (
    <dialog ref={ref} className={clase ? `ventana ${clase}` : 'ventana'} aria-label={titulo} onClose={onCerrar}
      onCancel={(e) => { if (confirmarCierre) { e.preventDefault(); void pedirCierre(); } }}   /* Esc: la pregunta es asíncrona, así que el cierre lo hace pedirCierre */
      onClick={(e) => { if (e.target === ref.current) void pedirCierre(); }}>
      <header className="ventana-cab">
        <div className="ventana-titulo"><strong>{titulo}</strong>{posicion && <span className="tenue">{posicion}</span>}</div>
        <div className="acciones">
          {navegar && <button type="button" className="boton chico" disabled={!onAnterior} onClick={onAnterior}>← Anterior</button>}
          {navegar && <button type="button" className="boton chico" disabled={!onSiguiente} onClick={onSiguiente}>Siguiente →</button>}
          <button type="button" className="boton chico" onClick={() => void pedirCierre()}>Cerrar ✕</button>
        </div>
      </header>
      <div className="ventana-cuerpo">{children}</div>
      {pie && <footer className="ventana-pie">{pie}</footer>}
    </dialog>
  );
}
