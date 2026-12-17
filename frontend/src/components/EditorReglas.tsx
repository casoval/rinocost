import { COLORES, MAX_REGLAS, NOMBRE_OP, operadoresDe } from '../reglas';
import type { ColorRegla, OpRegla, ReglaColor, TipoColumna } from '../types';

/** «Si la celda… píntala de…»: reglas de color de una columna, en la ventana de crear o editar. */
export function EditorReglas({ tipo, reglas, onCambiar }: { tipo: TipoColumna; reglas: ReglaColor[]; onCambiar: (r: ReglaColor[]) => void }) {
  const ops = operadoresDe({ tipo });
  const cambiar = (i: number, parte: Partial<ReglaColor>) => onCambiar(reglas.map((r, k) => (k === i ? { ...r, ...parte } : r)));
  const campo = (r: ReglaColor, i: number, cual: 'valor' | 'valor2') => (
    tipo === 'casilla'
      ? <select className="campo" aria-label={`Valor de la regla ${i + 1}`} value={r.valor ?? 'si'} onChange={(e) => cambiar(i, { valor: e.target.value })}>
          <option value="si">Sí</option><option value="no">No</option>
        </select>
      : <input className="campo" type={tipo === 'fecha' ? 'date' : 'text'} value={r[cual] ?? ''} maxLength={100}
               aria-label={`${cual === 'valor' ? 'Valor' : 'Segundo valor'} de la regla ${i + 1}`} onChange={(e) => cambiar(i, { [cual]: e.target.value })} />
  );
  return (
    <fieldset className="reglas">
      <legend>Colores según el valor</legend>
      {reglas.map((r, i) => (
        <div className="regla" key={i}>
          <select className="campo" aria-label={`Condición de la regla ${i + 1}`} value={r.op} onChange={(e) => cambiar(i, { op: e.target.value as OpRegla })}>
            {ops.map((o) => <option key={o} value={o}>{NOMBRE_OP[o]}</option>)}
          </select>
          {r.op !== 'vacio' && r.op !== 'no_vacio' && campo(r, i, 'valor')}
          {r.op === 'entre' && campo(r, i, 'valor2')}
          <select className={`campo color-${r.color}`} aria-label={`Color de la regla ${i + 1}`} value={r.color} onChange={(e) => cambiar(i, { color: e.target.value as ColorRegla })}>
            {COLORES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <button type="button" className="boton chico" aria-label={`Quitar la regla ${i + 1}`} onClick={() => onCambiar(reglas.filter((_, k) => k !== i))}>✕</button>
        </div>
      ))}
      {reglas.length < MAX_REGLAS && (
        <button type="button" className="boton chico" onClick={() => onCambiar([...reglas, { op: ops[0], color: 'amarillo', ...(tipo === 'casilla' ? { valor: 'si' } : {}) }])}>
          ＋ Regla de color
        </button>
      )}
      {reglas.length > 1 && <span className="tenue nota">Si se cumplen varias, vale la primera.</span>}
    </fieldset>
  );
}
