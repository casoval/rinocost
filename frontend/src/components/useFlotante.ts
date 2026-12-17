import { useCallback, useLayoutEffect, useState, type RefObject } from 'react';

export interface PosicionFlotante { top: number; left: number; ancho: number }

/**
 * Coloca un panel flotante (el calendario, la lista de países) junto a su campo. El panel se dibuja con `position: fixed` fuera del formulario
 * (en <body> o en la ventana modal), así ninguna tarjeta, tabla ni zona con scroll lo recorta. Devuelve la posición en píxeles de la página
 * (o null mientras se mide) para ponerla en `top`, `left` y `width`.
 *
 * Se abre debajo del campo y, si ahí no cabe, arriba. Se vuelve a colocar al cambiar el tamaño de la ventana o al hacer scroll.
 *
 * La app puede tener un `zoom` en toda la página (el tamaño de la interfaz): lo que mide getBoundingClientRect (píxeles de pantalla) y lo que se
 * escribe en left/top/width (píxeles de la página) difieren por ese factor. Se mide en el propio panel, así sirve en cualquier navegador.
 */
export function useFlotante(ancla: RefObject<HTMLElement>, panel: RefObject<HTMLElement>, abierto: boolean, anchoDeseado: number): PosicionFlotante | null {
  const [pos, setPos] = useState<PosicionFlotante | null>(null);

  const colocar = useCallback(() => {
    const r = ancla.current?.getBoundingClientRect();
    const el = panel.current;
    if (!r) return;
    const zoom = el && el.offsetWidth > 0 ? el.getBoundingClientRect().width / el.offsetWidth : 1;
    const ancho = Math.min(anchoDeseado * zoom, window.innerWidth - 16);   // en píxeles de pantalla
    const alto = el?.getBoundingClientRect().height ?? 340 * zoom;
    const left = Math.max(8, Math.min(r.left, window.innerWidth - ancho - 8));
    let top = r.bottom + 4;
    if (top + alto > window.innerHeight - 8 && r.top - alto - 4 >= 8) top = r.top - alto - 4;   // no cabe abajo: se abre hacia arriba
    const nuevo = { top: top / zoom, left: left / zoom, ancho: ancho / zoom };
    setPos((p) => (p && Math.abs(p.top - nuevo.top) < 0.5 && Math.abs(p.left - nuevo.left) < 0.5 && Math.abs(p.ancho - nuevo.ancho) < 0.5 ? p : nuevo));
  }, [ancla, panel, anchoDeseado]);

  useLayoutEffect(() => {
    if (!abierto) { setPos(null); return; }
    colocar();
    const otra = requestAnimationFrame(colocar);   // con el ancho ya puesto, el alto puede cambiar un poco: se vuelve a medir
    window.addEventListener('resize', colocar);
    window.addEventListener('scroll', colocar, true);
    return () => { cancelAnimationFrame(otra); window.removeEventListener('resize', colocar); window.removeEventListener('scroll', colocar, true); };
  }, [abierto, colocar]);

  return pos;
}
