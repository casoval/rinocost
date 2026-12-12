import { useState } from 'react';
import { api, mensajeDe } from '../api';
import type { PlantillaOut, ProyectoResumen } from '../types';
import { BotonPublicar } from './BotonPublicar';
import './plantillas.css';
import { confirmar } from '../avisos';

interface Props {
  plantillas: PlantillaOut[];
  /** Proyectos que ya existen: de uno se puede sacar una plantilla. */
  proyectos: ProyectoResumen[];
  onCambio: () => void;
  /** Abre el contenido de la plantilla en el editor de proyectos. */
  onEditar: (id: number) => void;
  /** Va a «Nuevo proyecto» con esta plantilla elegida. */
  onUsar: (id: number) => void;
  onMensaje: (texto: string, error?: boolean) => void;
}

const n = (v: number) => v.toLocaleString('es-BO');
const plural = (v: number, uno: string, varios: string) => `${n(v)} ${v === 1 ? uno : varios}`;

/** Plantillas de proyecto («Casa genérica»…): se crean, se duplican, se editan, se eliminan y se usan al crear un proyecto. */
export function Plantillas({ plantillas, proyectos, onCambio, onEditar, onUsar, onMensaje }: Props) {
  const [nuevo, setNuevo] = useState({ nombre: '', descripcion: '' });
  const [desde, setDesde] = useState({ proyectoId: '', nombre: '', descripcion: '' });
  const [editando, setEditando] = useState<{ id: number; nombre: string; descripcion: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);

  async function hacer(fn: () => Promise<void>) {
    setOcupado(true);
    try { await fn(); } catch (e) { onMensaje(mensajeDe(e), true); } finally { setOcupado(false); }
  }

  const crearVacia = () => hacer(async () => {
    const t = await api.crearPlantilla(nuevo.nombre.trim(), nuevo.descripcion.trim());
    setNuevo({ nombre: '', descripcion: '' }); onCambio();
    onMensaje(`Plantilla «${t.nombre}» creada. Agrega módulos e ítems; puedes traer ítems de tus bibliotecas.`);
    onEditar(t.id);
  });

  const desdeProyecto = () => hacer(async () => {
    const t = await api.plantillaDesdeProyecto(Number(desde.proyectoId), desde.nombre.trim(), desde.descripcion.trim());
    setDesde({ proyectoId: '', nombre: '', descripcion: '' }); onCambio();
    onMensaje(`Plantilla «${t.nombre}» guardada con ${plural(t.total_items, 'ítem', 'ítems')}. El proyecto original no cambió.`);
  });

  const duplicar = (t: PlantillaOut) => hacer(async () => {
    const c = await api.duplicarPlantilla(t.id); onCambio(); onMensaje(`Plantilla «${c.nombre}» creada como copia de «${t.nombre}».`);
  });

  const borrar = async (t: PlantillaOut) => {
    if (!(await confirmar({ titulo: 'Eliminar la plantilla', mensaje: `¿Eliminar la plantilla «${t.nombre}»? Los proyectos que ya se crearon con ella no cambian.`, peligro: true, aceptar: 'Eliminar' }))) return;
    void hacer(async () => { await api.borrarPlantilla(t.id); onCambio(); onMensaje(`Plantilla «${t.nombre}» eliminada.`); });
  };

  const guardarEdicion = () => editando && hacer(async () => {
    await api.editarPlantilla(editando.id, { nombre: editando.nombre.trim(), descripcion: editando.descripcion.trim() });
    setEditando(null); onCambio();
  });

  return (
    <section className="pantalla-pl" aria-labelledby="t-pl">
      <header className="cab-pl">
        <h2 id="t-pl">Mis plantillas</h2>
        <p className="tenue">
          Una plantilla es un <strong>presupuesto modelo</strong> (por ejemplo «Casa genérica de 2 plantas»): módulos e ítems con sus cantidades y su análisis de precio.
          Al crear un proyecto nuevo eliges una plantilla y se <strong>copia</strong>; cambiar el proyecto no cambia la plantilla.
        </p>
      </header>

      <div className="pl-crear">
        <div className="panel">
          <h3>Crear desde cero</h3>
          <p className="tenue">Una plantilla vacía que armas con módulos e ítems propios o traídos de tus bibliotecas.</p>
          <label className="pl-campo">Nombre
            <input className="campo" aria-label="Nombre de la plantilla nueva" value={nuevo.nombre} maxLength={200} placeholder="Ej.: Casa genérica de 2 plantas"
              onChange={(e) => setNuevo((x) => ({ ...x, nombre: e.target.value }))} />
          </label>
          <label className="pl-campo">Descripción <span className="tenue">(opcional)</span>
            <input className="campo" aria-label="Descripción de la plantilla nueva" value={nuevo.descripcion} maxLength={1000}
              onChange={(e) => setNuevo((x) => ({ ...x, descripcion: e.target.value }))} />
          </label>
          <button type="button" className="boton primario" disabled={ocupado || !nuevo.nombre.trim()} onClick={() => void crearVacia()}>+ Crear y armar</button>
        </div>

        <div className="panel">
          <h3>Guardar un proyecto como plantilla</h3>
          <p className="tenue">Toma un proyecto que ya armaste y guarda una copia como molde. El proyecto no cambia.</p>
          {proyectos.length === 0 ? <p className="tenue">Todavía no tienes proyectos.</p> : (
            <>
              <label className="pl-campo">Proyecto
                <select aria-label="Proyecto para guardar como plantilla" value={desde.proyectoId}
                  onChange={(e) => { const p = proyectos.find((x) => String(x.id) === e.target.value); setDesde((x) => ({ ...x, proyectoId: e.target.value, nombre: p ? p.nombre : '' })); }}>
                  <option value="">Elige un proyecto…</option>
                  {proyectos.map((p) => <option key={p.id} value={p.id}>{p.nombre} · {plural(p.total_items, 'ítem', 'ítems')}</option>)}
                </select>
              </label>
              <label className="pl-campo">Nombre de la plantilla
                <input className="campo" aria-label="Nombre de la plantilla desde el proyecto" value={desde.nombre} maxLength={200}
                  onChange={(e) => setDesde((x) => ({ ...x, nombre: e.target.value }))} />
              </label>
              <label className="pl-campo">Descripción <span className="tenue">(opcional)</span>
                <input className="campo" aria-label="Descripción de la plantilla desde el proyecto" value={desde.descripcion} maxLength={1000}
                  onChange={(e) => setDesde((x) => ({ ...x, descripcion: e.target.value }))} />
              </label>
              <button type="button" className="boton primario" disabled={ocupado || !desde.proyectoId || !desde.nombre.trim()} onClick={() => void desdeProyecto()}>Guardar como plantilla</button>
            </>
          )}
        </div>
      </div>

      {plantillas.length === 0 ? (
        <p className="panel pl-vacio">Aún no tienes plantillas. Crea una desde cero o guarda uno de tus proyectos como plantilla.</p>
      ) : (
        <ul className="pl-lista" aria-label="Plantillas">
          {plantillas.map((t) => (
            <li key={t.id} className="pl-tarjeta panel">
              {editando?.id === t.id ? (
                <div className="pl-edicion">
                  <label className="pl-campo">Nombre
                    <input className="campo" aria-label={`Nuevo nombre de ${t.nombre}`} value={editando.nombre} maxLength={200} onChange={(e) => setEditando({ ...editando, nombre: e.target.value })} />
                  </label>
                  <label className="pl-campo">Descripción
                    <input className="campo" aria-label={`Nueva descripción de ${t.nombre}`} value={editando.descripcion} maxLength={1000} onChange={(e) => setEditando({ ...editando, descripcion: e.target.value })} />
                  </label>
                  <div className="acciones">
                    <button type="button" className="boton primario" disabled={ocupado || !editando.nombre.trim()} onClick={() => void guardarEdicion()}>Guardar</button>
                    <button type="button" className="boton" onClick={() => setEditando(null)}>Cancelar</button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="pl-cab">
                    <h3>{t.nombre}</h3>
                    <span className="pl-cifras">{plural(t.total_modulos, 'módulo', 'módulos')} · {plural(t.total_items, 'ítem', 'ítems')}</span>
                  </div>
                  <p className="tenue pl-desc">{t.descripcion || 'Sin descripción.'}</p>
                  {t.modulos.length > 0 && (
                    <ul className="pl-modulos" aria-label={`Módulos de ${t.nombre}`}>
                      {t.modulos.map((m) => <li key={m}>{m}</li>)}
                      {t.total_modulos > t.modulos.length && <li className="mas">+{t.total_modulos - t.modulos.length} más</li>}
                    </ul>
                  )}
                  <div className="acciones pl-acc">
                    <button type="button" className="boton primario" onClick={() => onUsar(t.id)}>Usar en un proyecto nuevo</button>
                    <button type="button" className="boton" onClick={() => onEditar(t.id)}>Editar contenido</button>
                    <button type="button" className="boton" onClick={() => setEditando({ id: t.id, nombre: t.nombre, descripcion: t.descripcion ?? '' })}>Nombre y descripción</button>
                    <button type="button" className="boton" disabled={ocupado} onClick={() => void duplicar(t)}>Duplicar</button>
                    <BotonPublicar tipo="plantilla" objetoId={t.id} tituloInicial={t.nombre} descripcionInicial={t.descripcion} onMensaje={onMensaje} />
                    <button type="button" className="boton peligro-suave" disabled={ocupado} onClick={() => borrar(t)}>Eliminar</button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
