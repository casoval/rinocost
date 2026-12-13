import { useMemo, type ReactElement } from 'react';
import type { ContenidoBiblioteca, ContenidoProyecto, ItemBibPrevia } from '../tiposComunidad';

// La lista con casillas de lo que trae una publicación: sirve para elegir qué LLEVAR y qué COMPARTIR.
const norm = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const MAX_PREVIA = 3000;

export function ContenidoBib({ c, moneda, items, filtro, setFiltro, puedeElegir, marcar, verbo = 'Llevar' }: {
  c: ContenidoBiblioteca; moneda: string | null; items: Set<number>; filtro: string; setFiltro: (t: string) => void; puedeElegir: boolean; marcar: (ids: number[], poner: boolean) => void; verbo?: string;
}) {
  const visibles = useMemo(() => { const f = norm(filtro.trim()); return f ? c.items.filter((i) => norm(i.nombre).includes(f)) : c.items; }, [c.items, filtro]);
  const porGrupo = useMemo(() => { const m = new Map<number | null, ItemBibPrevia[]>(); for (const i of visibles) { const l = m.get(i.grupo_id) ?? []; l.push(i); m.set(i.grupo_id, l); } return m; }, [visibles]);
  const hijos = (padre: number | null) => c.grupos.filter((g) => g.padre_id === padre);
  const dentro = (gid: number): ItemBibPrevia[] => [...(porGrupo.get(gid) ?? []), ...hijos(gid).flatMap((h) => dentro(h.id))];

  const fila = (i: ItemBibPrevia) => (
    <li key={i.id} className="fila-prev">
      {puedeElegir && <input type="checkbox" aria-label={`${verbo} ${i.nombre}`} checked={items.has(i.id)} onChange={(e) => marcar([i.id], e.target.checked)} />}
      <span className="fp-nombre">{i.nombre}</span><span className="tenue">{i.unidad}</span>
      <span className="tenue" title="Costo directo con los precios de la persona autora">{i.costo_directo ? `${!moneda || moneda === 'BOB' ? 'Bs' : moneda} ${Number(i.costo_directo).toLocaleString('es-BO', { minimumFractionDigits: 2 })}${i.incompleto ? '*' : ''}` : '—'}</span>
    </li>
  );
  const grupo = (g: { id: number; nombre: string }): ReactElement | null => {
    const todos = dentro(g.id);
    if (filtro && todos.length === 0) return null;
    const marcados = todos.filter((i) => items.has(i.id)).length;
    return (
      <li key={g.id}>
        <details open={!!filtro}>
          <summary>
            {puedeElegir && <input type="checkbox" aria-label={`${verbo} todo el grupo ${g.nombre}`} checked={todos.length > 0 && marcados === todos.length}
                                   ref={(el) => { if (el) el.indeterminate = marcados > 0 && marcados < todos.length; }}
                                   onClick={(e) => e.stopPropagation()} onChange={(e) => marcar(todos.map((i) => i.id), e.target.checked)} />}
            <strong>{g.nombre}</strong> <span className="tenue">({todos.length})</span>
          </summary>
          <ul className="lista-prev">{(porGrupo.get(g.id) ?? []).map(fila)}{hijos(g.id).map(grupo)}</ul>
        </details>
      </li>
    );
  };
  const sueltos = porGrupo.get(null) ?? [];
  return (
    <>
      <div className="barra-prev">
        <input type="search" className="campo" value={filtro} onChange={(e) => setFiltro(e.target.value)} placeholder="Buscar ítem…" aria-label="Buscar ítem" />
        {puedeElegir && <><button type="button" className="boton chico" onClick={() => marcar(visibles.map((i) => i.id), true)}>Marcar todo</button>
          <button type="button" className="boton chico" onClick={() => marcar(c.items.map((i) => i.id), false)}>Quitar marcas</button></>}
      </div>
      {!puedeElegir && <p className="tenue">Inicia sesión para marcar lo que quieras llevar.</p>}
      {c.items.length === 0 ? <p className="tenue">Esta biblioteca no tiene ítems.</p> : (
        <ul className="lista-prev raiz">
          {hijos(null).map(grupo)}
          {sueltos.length > 0 && <li><details open={!!filtro || c.grupos.length === 0}><summary><strong>Sin grupo</strong> <span className="tenue">({sueltos.length})</span></summary><ul className="lista-prev">{sueltos.map(fila)}</ul></details></li>}
        </ul>
      )}
      <p className="tenue">Costo directo = suma de rendimiento × precio de cada línea, con los precios de quien publicó. * = le faltan datos a alguna línea.
        {c.truncado && ` Se muestran los primeros ${c.items.length.toLocaleString('es-BO')} de ${c.total_items.toLocaleString('es-BO')}; «Llevar todo» trae todos.`}</p>
    </>
  );
}

export function ContenidoProy({ c, items, modulos, filtro, setFiltro, puedeElegir, marcarItems, marcarModulo, verbo = 'Llevar' }: {
  c: ContenidoProyecto; items: Set<number>; modulos: Set<number>; filtro: string; setFiltro: (t: string) => void; puedeElegir: boolean;
  marcarItems: (ids: number[], poner: boolean) => void; marcarModulo?: (id: number, poner: boolean) => void; verbo?: string;
}) {
  const f = norm(filtro.trim());
  return (
    <>
      <div className="barra-prev"><input type="search" className="campo" value={filtro} onChange={(e) => setFiltro(e.target.value)} placeholder="Buscar ítem…" aria-label="Buscar ítem" /></div>
      {!puedeElegir && <p className="tenue">Inicia sesión para marcar lo que quieras llevar.</p>}
      {c.modulos.length === 0 ? <p className="tenue">No tiene módulos.</p> : (
        <ul className="lista-prev raiz">
          {c.modulos.map((m) => {
            const lista = f ? m.items.filter((i) => norm(i.descripcion).includes(f)) : m.items;
            if (f && lista.length === 0) return null;
            const entero = modulos.has(m.id);
            return (
              <li key={m.id}>
                <details open={!!f}>
                  <summary>
                    {puedeElegir && <input type="checkbox" aria-label={`${verbo} el módulo ${m.nombre}`} checked={entero || (!marcarModulo && m.items.length > 0 && m.items.every((i) => items.has(i.id)))} onClick={(e) => e.stopPropagation()} onChange={(e) => (marcarModulo ? marcarModulo(m.id, e.target.checked) : marcarItems(m.items.map((i) => i.id), e.target.checked))} />}
                    <strong>{m.codigo ? `${m.codigo} · ` : ''}{m.nombre}</strong> <span className="tenue">({m.items.length})</span>
                  </summary>
                  <ul className="lista-prev">
                    {lista.map((i) => (
                      <li key={i.id} className="fila-prev">
                        {puedeElegir && <input type="checkbox" aria-label={`${verbo} ${i.descripcion}`} checked={entero || items.has(i.id)} disabled={entero} onChange={(e) => marcarItems([i.id], e.target.checked)} />}
                        <span className="fp-nombre">{i.descripcion}</span><span className="tenue">{i.unidad}</span><span className="tenue">{i.cantidad}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            );
          })}
        </ul>
      )}
      <p className="tenue">Las cantidades son las de la persona autora; tú las ajustas al usar la plantilla.{c.truncado && ` Se muestran los primeros ${MAX_PREVIA} ítems; «Llevar todo» trae todos.`}</p>
    </>
  );
}
