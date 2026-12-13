import { useState } from 'react';
import type { Numeracion, ProyectoOut } from '../types';
import { Ventana } from './Ventana';

interface Props { proyecto: ProyectoOut; onCerrar: () => void; onGuardar: (c: Numeracion) => void }

export function ConfigNumeracion({ proyecto, onCerrar, onGuardar }: Props) {
  const [c, setC] = useState<Numeracion>(proyecto.numeracion);
  const unico = proyecto.modulos.length <= 1;
  return (
    <Ventana titulo="Numeración de módulos e ítems" navegar={false} onCerrar={onCerrar}
      pie={<div className="acciones">
        <button type="button" className="boton" onClick={() => setC({ modulo: 'M01', items: 'corrido', ocultar_modulos: false })}>Estándar</button>
        <button type="button" className="boton primario" onClick={() => onGuardar(c)}>Guardar</button>
      </div>}>
      <p><label>Código del primer módulo{' '}
        <input className="campo" list="fmt-modulo" maxLength={12} value={c.modulo} onChange={(e) => setC({ ...c, modulo: e.target.value })} />
        <datalist id="fmt-modulo">{['M01', 'M1', '1', 'Mod-01'].map((x) => <option key={x} value={x} />)}</datalist>
      </label> <small className="tenue">Termina en número: M01, M1, 1, Mod-01…</small></p>
      <p><label>Ítems{' '}
        <select value={c.items} onChange={(e) => setC({ ...c, items: e.target.value as Numeracion['items'] })}>
          <option value="corrido">Corridos en todo el proyecto: 1, 2, 3…</option>
          <option value="por_modulo">Por módulo: 1.1, 1.2… 2.1, 2.2…</option>
        </select>
      </label></p>
      <p><label><input type="checkbox" disabled={!unico} checked={unico && c.ocultar_modulos}
        onChange={(e) => setC({ ...c, ocultar_modulos: e.target.checked })} /> No mostrar módulos</label>
        {!unico && <small className="tenue"> (solo cuando hay un único módulo)</small>}</p>
    </Ventana>
  );
}
