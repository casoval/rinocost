import { textoDe } from '../reglas';
import { tipoDeFiltro, type Filtro } from '../vista';
import type { ColumnaOut } from '../types';

/** Campos para filtrar una columna, dentro de su menú «⋯». Filtra mientras se escribe. */
export function FiltroColumna({ columna, filtro, onFiltrar }: { columna: ColumnaOut; filtro: Filtro | undefined; onFiltrar: (f: Filtro | undefined) => void }) {
  const tipo = tipoDeFiltro(columna);
  const nombre = columna.titulo;
  if (tipo === 'texto') {
    const t = filtro?.tipo === 'texto' ? filtro.contiene : '';
    return <input className="campo filtro-campo" type="search" placeholder="Filtrar: contiene…" aria-label={`Filtrar ${nombre}`} value={t}
                  onChange={(e) => onFiltrar(e.target.value ? { tipo: 'texto', contiene: e.target.value } : undefined)} />;
  }
  if (tipo === 'rango') {
    const r = filtro?.tipo === 'rango' ? filtro : { tipo: 'rango' as const, min: '', max: '' };
    const poner = (parte: { min?: string; max?: string }) => {
      const n = { ...r, ...parte };
      onFiltrar(n.min || n.max ? n : undefined);
    };
    const clase = columna.tipo === 'fecha' ? 'date' : 'text';
    return (
      <div className="filtro-rango">
        <label>Desde <input className="campo" type={clase} inputMode="decimal" aria-label={`${nombre}: desde`} value={r.min} onChange={(e) => poner({ min: e.target.value })} /></label>
        <label>Hasta <input className="campo" type={clase} inputMode="decimal" aria-label={`${nombre}: hasta`} value={r.max} onChange={(e) => poner({ max: e.target.value })} /></label>
      </div>
    );
  }
  const todos = columna.tipo === 'casilla' ? ['Sí', 'No'] : [...(columna.config.opciones ?? []), ''];
  const marcados = filtro?.tipo === 'valores' ? filtro.valores : todos;
  return (
    <div className="filtro-valores">
      {todos.map((v) => (
        <label key={v} className="menu-opcion">
          <input type="checkbox" checked={marcados.includes(v)} onChange={(e) => {
            const nuevos = e.target.checked ? [...marcados, v] : marcados.filter((x) => x !== v);
            onFiltrar(todos.every((x) => nuevos.includes(x)) ? undefined : { tipo: 'valores', valores: nuevos });
          }} />
          <span>{textoDe(v) || '(vacías)'}</span>
        </label>
      ))}
    </div>
  );
}
