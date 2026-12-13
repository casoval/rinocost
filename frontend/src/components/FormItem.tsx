import { AreaNombre } from './AreaNombre';
import { useState, type FormEvent } from 'react';
import './nuevo.css';

export interface DatosItem { descripcion: string; unidad: string; cantidad: string; codigo?: string }

const UNIDADES = ['m', 'm2', 'm3', 'ml', 'pza', 'glb', 'u', 'kg', 'tn', 'l', 'gal', 'Hr', 'día', 'pto'];

interface Props {
  inicial?: DatosItem;
  virtual?: boolean;
  textoBoton: string;
  ocupado: boolean;
  onGuardar: (d: DatosItem) => void;
  onCancelar: () => void;
}

/** Formulario de una línea para crear o editar un ítem propio: descripción, unidad y cantidad. */
export function FormItem({ inicial, virtual, textoBoton, ocupado, onGuardar, onCancelar }: Props) {
  const [descripcion, setDescripcion] = useState(inicial?.descripcion ?? '');
  const [unidad, setUnidad] = useState(inicial?.unidad ?? '');
  const [cantidad, setCantidad] = useState(inicial?.cantidad ?? '');
  const [codigo, setCodigo] = useState(inicial?.codigo ?? '');
  const completo = descripcion.trim() !== '' && unidad.trim() !== '';

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (completo) onGuardar({ descripcion: descripcion.trim(), unidad: unidad.trim(), cantidad: cantidad.trim(), ...(virtual ? { codigo: codigo.trim() } : {}) });
  }

  return (
    <form className={virtual ? 'form-item con-codigo' : 'form-item'} onSubmit={enviar}>
      {virtual && (
        <label className="campo-sicoes">Código SICOES
          <input className="campo" value={codigo} onChange={(e) => setCodigo(e.target.value)} maxLength={20} />
        </label>
      )}
      <label>Descripción *
        <AreaNombre className="campo area-nombre" value={descripcion} onChange={(e) => setDescripcion(e.target.value)} maxLength={1000} autoFocus required />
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
