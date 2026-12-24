/**
 * Teléfono: cada tabla de datos se dibuja como una lista de tarjetas (rótulo: valor), así se ve completa sin deslizar de lado.
 * Aquí solo se marca qué tablas pueden hacerlo y se copian los títulos de columna a cada celda (atributo data-tm);
 * el dibujo lo hace movil-completo.css. Las tablas con celdas combinadas o con su propio diseño móvil se dejan como están.
 */
// La tabla principal del presupuesto tiene su propio diseño móvil; las tablas ANIDADAS en el detalle de un ítem (el APU) sí se vuelven tarjetas.
const EXCLUIDAS = '.tabla-presupuesto > table, table.tabla-lista, .adm-usuarios table, table.chica, table.no-tarjetas, .fecha-panel table, table.b2-seccion, table.b2-generales, table.b2-cierre';

function marcar(t: HTMLTableElement): void {
  if (t.matches(EXCLUIDAS)) return;
  const fila = t.tHead?.rows[t.tHead.rows.length - 1];
  if (!fila) return;
  const titulos = Array.from(fila.cells).map((c) => (c.textContent ?? '').trim());
  if (titulos.length < 2 || Array.from(fila.cells).some((c) => c.colSpan > 1)) return;
  t.setAttribute('data-tarjetas', '1');
  for (const cuerpo of Array.from(t.tBodies)) {
    for (const tr of Array.from(cuerpo.rows)) {
      const celdas = Array.from(tr.cells);
      if (celdas.length !== titulos.length || celdas.some((c) => c.colSpan > 1)) { tr.setAttribute('data-tm-libre', '1'); continue; }
      tr.removeAttribute('data-tm-libre');
      celdas.forEach((c, i) => { if (titulos[i]) c.setAttribute('data-tm', titulos[i]); else c.removeAttribute('data-tm'); });
    }
  }
}

export function instalarTablasMovil(): void {
  if (typeof window === 'undefined' || !window.matchMedia) return;
  const mq = window.matchMedia('(max-width:800px)');
  let pendiente = 0;
  const pasar = () => { pendiente = 0; if (mq.matches) document.querySelectorAll('table').forEach((t) => marcar(t as HTMLTableElement)); };
  const agendar = () => { if (!pendiente) pendiente = window.setTimeout(pasar, 60); };
  new MutationObserver(agendar).observe(document.body, { childList: true, subtree: true });
  mq.addEventListener('change', agendar);
  agendar();
}
