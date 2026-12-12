import { useMemo, useState } from 'react';
import { api, mensajeDe } from '../api';
import { agregarSeccion, copia, problemasModelo, tiposLibres } from '../modeloCalculo';
import type { ModeloCostos } from '../types';
import { PanelFormulas } from './PanelFormulas';
import { SelectorModo, type ModoModelo } from './SelectorModo';
import { Ventana } from './Ventana';
import { confirmar } from '../avisos';

interface Props {
  /** El perfil a editar (tiene `id`). Se trabaja sobre una copia: nada cambia hasta pulsar «Guardar». */
  perfil: ModeloCostos;
  modo: ModoModelo;
  onModo: (m: ModoModelo) => void;
  onGuardado: (m: ModeloCostos) => void;
  onCerrar: () => void;
  /** Si viene, se edita el modelo de UN proyecto (no un perfil): guardar llama a esto y devuelve el modelo guardado. */
  alGuardar?: (m: ModeloCostos) => Promise<ModeloCostos>;
}

/** Ventana para armar las fórmulas de un perfil: conceptos con letra, porcentaje y fórmula, y el resultado con costos de ejemplo. */
export function EditorModelo({ perfil, modo, onModo, onGuardado, onCerrar, alGuardar }: Props) {
  const simple = modo === 'simple';
  const enProyecto = alGuardar !== undefined;
  const original = useMemo(() => JSON.stringify(perfil), [perfil]);
  const [modelo, setModelo] = useState<ModeloCostos>(() => copia(perfil));
  const [guardado, setGuardado] = useState(original);        // lo último que está en el servidor
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [nuevaSeccion, setNuevaSeccion] = useState({ titulo: '', tipo: '' });

  const sucio = JSON.stringify(modelo) !== guardado;
  const problemas = useMemo(() => problemasModelo(modelo), [modelo]);
  const libres = tiposLibres(modelo);
  const cambiar = (m: ModeloCostos) => { setModelo(m); setAviso(''); };

  async function guardar() {
    if (perfil.id == null && !enProyecto) return;
    setOcupado(true); setError('');
    try {
      const m = alGuardar ? await alGuardar({ ...modelo, nombre: modelo.nombre.trim() }) : await api.actualizarPerfil(perfil.id as number, modelo.nombre.trim(), modelo);
      const limpio = { ...modelo, nombre: m.nombre };
      setModelo(limpio); setGuardado(JSON.stringify(limpio));
      setAviso(enProyecto ? 'Guardado: los precios de los ítems con APU se recalcularon. Solo cambió este proyecto.'
        : 'Guardado. Los proyectos que ya usan este perfil conservan su copia; los nuevos usarán esta versión.');
      onGuardado(m);
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  async function descartar() {
    if (sucio && !(await confirmar({ titulo: 'Descartar los cambios', mensaje: '¿Descartar los cambios y volver a la última versión guardada?', peligro: true, aceptar: 'Descartar' }))) return;
    setModelo(JSON.parse(guardado) as ModeloCostos); setError(''); setAviso('');
  }

  const pie = (
    <>
      <span className={sucio ? 'estado sucio' : 'estado'} role="status">
        {sucio ? '● Cambios sin guardar' : '✓ Todo guardado'}
        {problemas.length > 0 && <span className="estado-prob"> · {problemas.length} cosa(s) por corregir</span>}
      </span>
      <span className="acciones">
        <button type="button" className="boton" disabled={!sucio || ocupado} onClick={descartar}>Descartar cambios</button>
        <button type="button" className="boton primario" disabled={!sucio || ocupado || problemas.length > 0 || !modelo.nombre.trim()}
          title={problemas.length ? 'Corrige lo marcado en rojo para poder guardar' : undefined} onClick={() => void guardar()}>
          {ocupado ? 'Guardando…' : 'Guardar'}
        </button>
      </span>
    </>
  );

  return (
    <Ventana titulo={enProyecto ? `Editar el cálculo de este proyecto · ${perfil.nombre}` : `Editar perfil · ${perfil.nombre}`} navegar={false} clase="ancha" pie={pie} onCerrar={onCerrar}
      confirmarCierre={() => !sucio || confirmar({ titulo: 'Cambios sin guardar', mensaje: 'Tienes cambios sin guardar. ¿Cerrar sin guardarlos?', peligro: true, aceptar: 'Cerrar sin guardar', cancelar: 'Seguir editando' })}>
      <div className="editor-modelo pantalla-mod">
        <div className="editor-cab">
          {simple ? (
            <p className="tenue">
              Cambia los nombres y porcentajes, y agrega o quita conceptos. Cada porcentaje se calcula sobre lo que dice «Se calcula sobre».
              Para armar fórmulas distintas, cambia a <strong>Experto</strong>.
            </p>
          ) : (
            <p className="tenue">
              Cada concepto tiene una <strong>letra</strong>. La columna «Se calcula sobre» dice con qué letras se suma la base del porcentaje
              (por ejemplo, <em>G = 10 % de A + B + C</em>). Solo puedes usar conceptos que estén <strong>antes</strong>.
              En el nombre, escribe <code>{'{pct}'}</code> donde quieras que aparezca el porcentaje.
            </p>
          )}
          <SelectorModo modo={modo} onModo={onModo} />
        </div>
        <div className="datos-modelo">
          <label className="campo-col">{enProyecto ? 'Nombre del modelo' : 'Nombre del perfil'}
            <input className="campo" aria-label={enProyecto ? 'Nombre del modelo' : 'Nombre del perfil'} value={modelo.nombre} onChange={(e) => cambiar({ ...modelo, nombre: e.target.value })} />
          </label>
          <label className="campo-col crece">Descripción <span className="tenue">(opcional)</span>
            <input className="campo" aria-label="Descripción del modelo" value={modelo.descripcion} onChange={(e) => cambiar({ ...modelo, descripcion: e.target.value })} />
          </label>
          {!simple && <label className="campo-col">Decimales del precio
            <select aria-label="Decimales del precio" value={modelo.decimales} onChange={(e) => cambiar({ ...modelo, decimales: Number(e.target.value) })}>
              {[0, 1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>}
        </div>

        {error && <p className="mensaje error" role="alert">{error}</p>}
        {aviso && <p className="mensaje" role="status">{aviso}</p>}

        <PanelFormulas modelo={modelo} onCambiar={cambiar} simple={simple} />

        {!simple && <div className="nueva-seccion">
          <strong>Agregar una sección</strong>
          <input className="campo" aria-label="Nombre de la sección nueva" placeholder="p. ej. «IMPREVISTOS»" value={nuevaSeccion.titulo}
            onChange={(e) => setNuevaSeccion((n) => ({ ...n, titulo: e.target.value }))} />
          <select aria-label="Qué suma la sección nueva" value={nuevaSeccion.tipo} onChange={(e) => setNuevaSeccion((n) => ({ ...n, tipo: e.target.value }))}>
            <option value="">Solo porcentajes (no suma recursos)</option>
            {libres.map((t) => <option key={t.id} value={t.id}>Suma los recursos de {t.nombre.toLowerCase()}</option>)}
          </select>
          <button type="button" className="boton" disabled={!nuevaSeccion.titulo.trim()}
            onClick={() => { cambiar(agregarSeccion(modelo, nuevaSeccion.titulo, nuevaSeccion.tipo || null)); setNuevaSeccion({ titulo: '', tipo: '' }); }}>+ Agregar sección</button>
        </div>}

        {problemas.length > 0 && (
          <div className="aviso-rango" role="status">
            <strong>Para poder guardar, corrige:</strong>
            <ul>{problemas.map((t) => <li key={t}>{t}</li>)}</ul>
          </div>
        )}
      </div>
    </Ventana>
  );
}
