import { useState, type FormEvent } from 'react';
import './nuevo.css';

export interface DatosItem { descripcion: string; unidad: string; cantidad: string }

const UNIDADES = ['m', 'm2', 'm3', 'ml', 'pza', 'glb', 'u', 'kg', 'tn', 'l', 'gal', 'Hr', 'día', 'pto'];

interface Props {
  inicial?: DatosItem;
  textoBoton: string;
  ocupado: boolean;
  onGuardar: (d: DatosItem) => void;
  onCancelar: () => void;
}

/** Formulario de una línea para crear o editar un ítem propio: descripción, unidad y cantidad. */
export function FormItem({ inicial, textoBoton, ocupado, onGuardar, onCancelar }: Props) {
  const [descripcion, setDescripcion] = useState(inicial?.descripcion ?? '');
  const [unidad, setUnidad] = useState(inicial?.unidad ?? '');
  const [cantidad, setCantidad] = useState(inicial?.cantidad ?? '');
  const completo = descripcion.trim() !== '' && unidad.trim() !== '';

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (completo) onGuardar({ descripcion: descripcion.trim(), unidad: unidad.trim(), cantidad: cantidad.trim() });
  }

  return (
    <form className="form-item" onSubmit={enviar}>
      <label>Descripción *
        <input className="campo" value={descripcion} onChange={(e) => setDescripcion(e.target.value)} maxLength={1000} autoFocus required />
      </label>
      <label>Unidad *
        <input className="campo" list="unidades-comunes" value={unidad} onChange={(e) => setUnidad(e.target.value)} maxLength={20} required />
        <datalist id="unidades-comunes">{UNIDADES.map((u) => <option key={u} value={u} />)}</datalist>
      </label>
      <label>Cantidad
        <input className="campo campo-num" inputMode="decimal" value={cantidad} onChange={(e) => setCantidad(e.target.value)} placeholder="0,00" />
      </label>
      <div className="acciones">
        <button type="submit" className="boton primario" disabled={ocupado || !completo}>{textoBoton}</button>
        <button type="button" className="boton" onClick={onCancelar}>Cancelar</button>
      </div>
    </form>
  );
}
