import { useState, type FormEvent } from 'react';
import type { ProyectoDatos, ProyectoOut } from '../types';
import './nuevo.css';

interface Props {
  proyecto: ProyectoOut;
  guardando: boolean;
  onGuardar: (cambios: ProyectoDatos) => void;
  onCancelar: () => void;
}

/** Formulario para cambiar el nombre y los datos del proyecto (sirve para los importados del B-1 y para los creados en blanco). */
export function DatosProyecto({ proyecto, guardando, onGuardar, onCancelar }: Props) {
  const [nombre, setNombre] = useState(proyecto.nombre);
  const [entidad, setEntidad] = useState(proyecto.entidad ?? '');
  const [ubicacion, setUbicacion] = useState(proyecto.ubicacion ?? '');
  const [notas, setNotas] = useState(proyecto.notas ?? '');

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (nombre.trim() === '') return;
    onGuardar({ nombre: nombre.trim(), entidad: entidad.trim() || null, ubicacion: ubicacion.trim() || null, notas: notas.trim() || null });
  }

  return (
    <form className="panel datos-proyecto" onSubmit={enviar} aria-label="Datos del proyecto">
      <label className="nuevo-campo">
        <span>Nombre del proyecto *</span>
        <input className="campo" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={200} autoFocus required />
      </label>
      <div className="nuevo-fila">
        <label className="nuevo-campo">
          <span>Cliente o entidad</span>
          <input className="campo" value={entidad} onChange={(e) => setEntidad(e.target.value)} maxLength={200} />
        </label>
        <label className="nuevo-campo">
          <span>Ubicación</span>
          <input className="campo" value={ubicacion} onChange={(e) => setUbicacion(e.target.value)} maxLength={200} />
        </label>
      </div>
      <label className="nuevo-campo">
        <span>Notas</span>
        <textarea className="campo" rows={2} value={notas} onChange={(e) => setNotas(e.target.value)} />
      </label>
      <div className="acciones">
        <button type="submit" className="boton primario" disabled={guardando || nombre.trim() === ''}>Guardar</button>
        <button type="button" className="boton" onClick={onCancelar}>Cancelar</button>
      </div>
    </form>
  );
}
