import { useRef, useState, type FormEvent } from 'react';
import type { ModeloCostos, ProyectoNuevo } from '../types';
import './nuevo.css';

type Como = 'blanco' | 'b1';

interface Props {
  modelos: ModeloCostos[];
  ocupado: boolean;
  onCrearBlanco: (datos: ProyectoNuevo) => void;
  onImportarB1: (archivo: File, nombre: string, modelo: string) => void;
}

const OPCIONES: { id: Como; titulo: string; ayuda: string; pasos: string }[] = [
  {
    id: 'blanco',
    titulo: 'Proyecto en blanco',
    ayuda: 'Armas el presupuesto desde cero, como en cualquier programa de presupuestos.',
    pasos: 'Pones el nombre, creas tus módulos y agregas ítems propios o traídos de tus bibliotecas.',
  },
  {
    id: 'b1',
    titulo: 'Importar el B-1 de una convocatoria',
    ayuda: 'Subes el Formulario B-1 (PDF) y se leen los módulos, ítems, unidades y cantidades.',
    pasos: 'Luego importas las especificaciones del pliego y vinculas tus APU.',
  },
];

/** Pantalla para empezar un proyecto: en blanco o desde el Formulario B-1. */
export function NuevoProyecto({ modelos, ocupado, onCrearBlanco, onImportarB1 }: Props) {
  const [como, setComo] = useState<Como>('blanco');
  const [nombre, setNombre] = useState('');
  const [entidad, setEntidad] = useState('');
  const [ubicacion, setUbicacion] = useState('');
  const [notas, setNotas] = useState('');
  const [modelo, setModelo] = useState('predefinido:bolivia_b2');
  const [archivo, setArchivo] = useState<File | null>(null);
  const entrada = useRef<HTMLInputElement>(null);

  const puedeEnviar = !ocupado && (como === 'blanco' ? nombre.trim() !== '' : archivo !== null);

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (!puedeEnviar) return;
    if (como === 'blanco') {
      onCrearBlanco({ nombre: nombre.trim(), entidad: entidad.trim(), ubicacion: ubicacion.trim(), notas: notas.trim(), modelo });
    } else if (archivo) {
      onImportarB1(archivo, nombre, modelo);
    }
  }

  return (
    <section className="nuevo">
      <h2>Nuevo proyecto</h2>
      <p className="tenue">Elige cómo quieres empezar. Después puedes cambiar el nombre y los datos cuando quieras.</p>

      <div className="nuevo-opciones" role="radiogroup" aria-label="Cómo empezar el proyecto">
        {OPCIONES.map((o) => (
          <label key={o.id} className={como === o.id ? 'nuevo-opcion activa' : 'nuevo-opcion'}>
            <input type="radio" name="como" value={o.id} checked={como === o.id} onChange={() => setComo(o.id)} />
            <strong>{o.titulo}</strong>
            <span>{o.ayuda}</span>
            <span className="tenue">{o.pasos}</span>
          </label>
        ))}
      </div>

      <form className="panel nuevo-form" onSubmit={enviar}>
        <label className="nuevo-campo">
          <span>Nombre del proyecto{como === 'blanco' ? ' *' : ' (opcional: si lo dejas vacío se usa el del archivo)'}</span>
          <input className="campo" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={200}
                 placeholder="Ej.: Construcción de vivienda familiar" autoFocus required={como === 'blanco'} />
        </label>

        {como === 'blanco' && (
          <>
            <div className="nuevo-fila">
              <label className="nuevo-campo">
                <span>Cliente o entidad</span>
                <input className="campo" value={entidad} onChange={(e) => setEntidad(e.target.value)} maxLength={200} />
              </label>
              <label className="nuevo-campo">
                <span>Ubicación</span>
                <input className="campo" value={ubicacion} onChange={(e) => setUbicacion(e.target.value)} maxLength={200}
                       placeholder="Ciudad, zona…" />
              </label>
            </div>
            <label className="nuevo-campo">
              <span>Notas</span>
              <textarea className="campo" rows={2} value={notas} onChange={(e) => setNotas(e.target.value)} />
            </label>
          </>
        )}

        {como === 'b1' && (
          <div className="nuevo-campo">
            <span>Formulario B-1 (PDF) *</span>
            <div className="acciones">
              <button type="button" className="boton" onClick={() => entrada.current?.click()}>
                {archivo ? 'Cambiar archivo' : 'Elegir archivo…'}
              </button>
              <span className="tenue">{archivo ? archivo.name : 'Ningún archivo elegido'}</span>
            </div>
            <input ref={entrada} type="file" accept="application/pdf,.pdf" hidden
                   onChange={(e) => { setArchivo(e.target.files?.[0] ?? null); e.target.value = ''; }} />
          </div>
        )}

        <label className="nuevo-campo">
          <span>Modelo de cálculo del precio</span>
          <select value={modelo} onChange={(e) => setModelo(e.target.value)}>
            {modelos.map((m) => (
              <option key={m.clave} value={m.clave}>{m.propio ? `★ ${m.nombre}` : m.nombre}</option>
            ))}
          </select>
          <span className="tenue">Cómo se pasa del costo directo al precio unitario. Se puede cambiar después, dentro del proyecto.</span>
        </label>

        <div className="acciones">
          <button type="submit" className="boton primario" disabled={!puedeEnviar}>
            {ocupado ? 'Creando…' : como === 'blanco' ? 'Crear proyecto' : 'Leer el B-1 y crear el proyecto'}
          </button>
        </div>
      </form>
    </section>
  );
}
