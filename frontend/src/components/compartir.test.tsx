import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ContenidoProy } from './ContenidoCompartido';
import { SelectorCompartir } from './SelectorCompartir';

describe('compartir solo una parte', () => {
  it('por defecto se comparte todo y no se pide el contenido', () => {
    const html = renderToStaticMarkup(<SelectorCompartir tipo="biblioteca" objetoId={1} valor={null} onCambio={() => {}} />);
    expect(html).toContain('Solo algunos ítems');
    expect(html).not.toContain('marcados');
  });

  it('al compartir, un módulo aparece marcado solo si todos sus ítems lo están', () => {
    const c = { modulos: [{ id: 1, codigo: 'M1', nombre: 'Obra', items: [{ id: 5, descripcion: 'Muro', unidad: 'm2', cantidad: '1' }] }], total_items: 1, truncado: false };
    const dibujar = (ids: number[]) => renderToStaticMarkup(<ContenidoProy c={c} items={new Set(ids)} modulos={new Set()} filtro="" setFiltro={() => {}} puedeElegir verbo="Compartir" marcarItems={() => {}} />);
    expect(dibujar([5])).toMatch(/<input[^>]*aria-label="Compartir el módulo Obra"[^>]*checked/);
    expect(dibujar([])).not.toMatch(/<input[^>]*aria-label="Compartir el módulo Obra"[^>]*checked/);
  });
});
