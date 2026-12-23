/** Ajustes de un encabezado con el ratón: arrastrar el borde derecho cambia el ancho (doble clic = automático; con teclado, ← →)
 *  y arrastrar el título lleva la columna a otro lugar. Lo usan los encabezados propios e integrados (ColumnasPropias.tsx). */
import { useRef, useState, type CSSProperties, type DragEvent, type KeyboardEvent, type PointerEvent } from 'react';
import { acotarAncho } from '../vistaColumnas';

const TIPO = 'text/x-columna';

export interface Ajustes {
  id: string;
  ocupado: boolean;
  onAncho: (px: number | null) => void | Promise<void>;
  /** La columna `origen` se soltó sobre esta: antes (mitad izquierda) o después. */
  onSoltar: (origen: string, antes: boolean) => void;
}

export function useAjusteCabecera({ id, ocupado, onAncho, onSoltar }: Ajustes, titulo: string) {
  const th = useRef<HTMLTableCellElement>(null);
  const [vivo, setVivo] = useState<number | null>(null); // el ancho mientras se arrastra (y hasta que el servidor responde)
  const [lado, setLado] = useState<'antes' | 'despues' | null>(null);
  const inicio = useRef<{ x: number; ancho: number; escala: number } | null>(null);

  // El tema escala la página con CSS «zoom»: las medidas en pantalla y los píxeles de la página no siempre son los mismos.
  const medir = () => {
    const el = th.current!;
    return { ancho: el.offsetWidth, escala: el.getBoundingClientRect().width / el.offsetWidth || 1 };
  };
  const fijar = async (px: number | null) => {
    await onAncho(px);
    setVivo(null);
  };
  const antesDe = (e: DragEvent) => {
    const r = th.current!.getBoundingClientRect();
    return e.clientX < r.left + r.width / 2;
  };

  const celda = {
    ref: th,
    onDragOver: (e: DragEvent) => {
      if (!e.dataTransfer.types.includes(TIPO)) return;
      e.preventDefault();
      setLado(antesDe(e) ? 'antes' : 'despues');
    },
    onDragLeave: (e: DragEvent) => { if (!th.current?.contains(e.relatedTarget as Node | null)) setLado(null); },
    onDrop: (e: DragEvent) => {
      const origen = e.dataTransfer.getData(TIPO);
      setLado(null);
      if (!origen) return;
      e.preventDefault();
      if (origen !== id) onSoltar(origen, antesDe(e));
    },
  };
  /** Para el título: es el «asa» con la que se arrastra la columna. */
  const asa = {
    draggable: !ocupado,
    onDragStart: (e: DragEvent) => {
      e.dataTransfer.setData(TIPO, id);
      e.dataTransfer.effectAllowed = 'move';
      if (th.current) e.dataTransfer.setDragImage(th.current, 10, 10);
    },
  };
  const tirador = (
    <span
      className="col-tirador" role="separator" aria-orientation="vertical" aria-label={`Ancho de la columna ${titulo}`}
      title="Arrastra para cambiar el ancho. Doble clic: automático." tabIndex={0}
      onPointerDown={(e: PointerEvent<HTMLSpanElement>) => {
        if (ocupado || e.button !== 0) return;
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        inicio.current = { x: e.clientX, ...medir() };
      }}
      onPointerMove={(e) => {
        const i = inicio.current;
        if (i) setVivo(acotarAncho(id, i.ancho + (e.clientX - i.x) / i.escala));
      }}
      onPointerUp={(e) => {
        const i = inicio.current;
        inicio.current = null;
        if (i && Math.abs(e.clientX - i.x) > 2) void fijar(acotarAncho(id, i.ancho + (e.clientX - i.x) / i.escala));
        else setVivo(null); // un clic sin arrastrar no cambia nada
      }}
      onPointerCancel={() => { inicio.current = null; setVivo(null); }}
      onDoubleClick={() => { if (!ocupado) void fijar(null); }}
      onKeyDown={(e: KeyboardEvent) => {
        if (ocupado || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
        e.preventDefault();
        const px = acotarAncho(id, medir().ancho + (e.key === 'ArrowLeft' ? -10 : 10));
        setVivo(px);
        void fijar(px);
      }}
    />
  );
  /** Estilo de la celda: con un ancho elegido (o mientras se arrastra) se le pide ese exacto. */
  const estilo = (guardado: number | undefined): CSSProperties | undefined => {
    const w = vivo ?? guardado;
    return w ? { width: w, minWidth: w, maxWidth: w } : undefined;
  };
  return { celda, asa, tirador, estilo, claseSoltar: lado ? `soltar-${lado}` : '', vivo };
}
