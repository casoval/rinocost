import { useCinta } from '../cintaContexto';
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { copia, formulaTexto, mapaLetras } from '../modeloCalculo';
import type { ModeloCostos } from '../types';
import { EditorModelo } from './EditorModelo';
import { PanelFormulas } from './PanelFormulas';
import { SelectorModo, useModoModelo } from './SelectorModo';
import './modelos.css';
import { confirmar, pedirTexto } from '../avisos';

interface Props { modelos: ModeloCostos[]; onCambio: () => void }

/** Modelos de cálculo: a la izquierda la lista, a la derecha las fórmulas del elegido (como el «Normas de cálculo» de otros programas, pero editable). */
export function Modelos({ modelos, onCambio }: Props) {
  const [modo, setModo] = useModoModelo();
  const simple = modo === 'simple';
  const [sel, setSel] = useState<string>('');
  const [editando, setEditando] = useState<ModeloCostos | null>(null);
  const [msg, setMsg] = useState<{ texto: string; error: boolean }>({ texto: '', error: false });

  const esperando = useRef<string | null>(null);   // perfil recién creado: aún no llegó en la lista recargada, no hay que saltar al primero
  useEffect(() => {
    if (modelos.some((m) => m.clave === sel)) { if (esperando.current === sel) esperando.current = null; return; }
    if (modelos.length && esperando.current !== sel) setSel(modelos[0].clave ?? '');
  }, [modelos, sel]);
  const actual = modelos.find((m) => m.clave === sel);
  const base = modelos.filter((m) => !m.propio);
  const propios = modelos.filter((m) => m.propio);
  const mapa = useMemo(() => (actual ? mapaLetras(actual) : null), [actual]);
  const avisar = (texto: string, error = false) => setMsg({ texto, error });

  async function copiar(m: ModeloCostos, abrir: boolean) {
    const nombre = await pedirTexto({ titulo: 'Copiar el perfil', etiqueta: 'Nombre del perfil nuevo', ejemplo: 'p. ej. Licitación Potosí', valor: m.propio ? `${m.nombre} (copia)` : `${m.nombre} (mío)`, aceptar: 'Crear' });
    if (!nombre) return;
    try {
      const nuevo = await api.crearPerfil(nombre, { ...copia(m), nombre });
      esperando.current = nuevo.clave ?? `perfil:${nuevo.id}`; onCambio(); setSel(esperando.current);
      if (abrir) setEditando(nuevo); else avisar(`Perfil «${nombre}» creado.`);
    } catch (e) { avisar(mensajeDe(e), true); }
  }
  /** Un modelo en blanco: solo suma el costo directo (materiales, mano de obra y equipo); los cargos los agrega quien lo crea. */
  async function desdeCero() {
    const vacio = modelos.find((m) => m.clave === 'predefinido:costo_directo') ?? modelos.find((m) => !m.propio && m.secciones.every((s) => s.pasos.length === 0));
    if (!vacio) { avisar('No encuentro el modelo base «Solo costo directo» para partir de cero.', true); return; }
    const nombre = await pedirTexto({ titulo: 'Modelo nuevo', etiqueta: 'Nombre del modelo', ejemplo: 'p. ej. Obra privada Santa Cruz', aceptar: 'Crear' });
    if (!nombre) return;
    try {
      const nuevo = await api.crearPerfil(nombre, { ...copia(vacio), nombre, descripcion: '', nota: '' });
      esperando.current = nuevo.clave ?? `perfil:${nuevo.id}`; onCambio(); setSel(esperando.current); setEditando(nuevo);
    } catch (e) { avisar(mensajeDe(e), true); }
  }
  async function borrar(m: ModeloCostos) {
    if (m.id == null || !(await confirmar({ titulo: 'Eliminar el perfil', mensaje: `¿Eliminar el perfil «${m.nombre}»? Los proyectos que ya lo usan conservan su copia.`, peligro: true, aceptar: 'Eliminar' }))) return;
    try { await api.borrarPerfil(m.id); onCambio(); setSel(''); avisar(`Perfil «${m.nombre}» eliminado.`); } catch (e) { avisar(mensajeDe(e), true); }
  }

  useCinta('modelos', 1, [
    { titulo: 'Modelo', comandos: [
      { id: 'desde-cero', titulo: 'Nuevo modelo', icono: 'carpetaMas', destacado: true, ayuda: 'Crear un modelo nuevo desde cero', onClick: () => void desdeCero() },
      { id: 'copiar', titulo: 'Copiar como mío', icono: 'duplicar', deshabilitado: !actual, ayuda: 'Copiar el modelo elegido a tus perfiles', onClick: () => actual && void copiar(actual, true) },
    ] },
    ...(actual ? [actual.propio
      ? { titulo: 'Mi perfil', comandos: [
          { id: 'editar', titulo: 'Editar fórmulas', icono: 'editar' as const, destacado: true, onClick: () => setEditando(actual) },
          { id: 'duplicar', titulo: 'Duplicar', icono: 'duplicar' as const, onClick: () => void copiar(actual, false) },
          { id: 'eliminar', titulo: 'Eliminar', icono: 'papelera' as const, peligro: true, onClick: () => void borrar(actual) },
        ] }
      : { titulo: 'Modelo base', comandos: [
          { id: 'crear-perfil', titulo: 'Crear mi perfil', icono: 'editar' as const, destacado: true, ayuda: 'Crear mi perfil con este modelo', onClick: () => void copiar(actual, true) },
        ] }] : []),
  ]);

  const fila = (m: ModeloCostos) => (
    <li key={m.clave}>
      <button type="button" className={m.clave === sel ? 'modelo-item activo' : 'modelo-item'} aria-current={m.clave === sel} onClick={() => setSel(m.clave ?? '')}>
        <span className="modelo-ico" aria-hidden="true">{m.propio ? '★' : '▤'}</span>
        <span className="modelo-txt"><strong>{m.nombre}</strong><span className="tenue">{m.secciones.reduce((n, s) => n + s.pasos.length, 0)} conceptos · {m.propio ? 'tuyo' : 'modelo base'}</span></span>
      </button>
    </li>
  );

  return (
    <section className="pantalla-mod" aria-labelledby="t-mod">
      <header className="cab-modelos">
        <div className="cab-linea">
          <h2 id="t-mod">Modelos de cálculo</h2>
          <SelectorModo modo={modo} onModo={setModo} />
        </div>
        <p className="tenue">
          Definen cómo se pasa del <strong>costo directo</strong> (materiales, mano de obra y equipo) al <strong>precio unitario</strong>: cargas sociales, impuestos, gastos
          generales, utilidad… Los <em>modelos base</em> no se modifican: crea <strong>tu perfil</strong> a partir de uno y edítalo a tu gusto.
        </p>
        <p className="tenue">
          Esta pantalla es tu <strong>biblioteca</strong> de puntos de partida. Para cambiar un dato (la utilidad, las cargas sociales…) solo en un
          proyecto, hazlo en la pestaña <strong>Cálculo</strong> de ese proyecto: ahí el cambio no afecta a otros proyectos ni a esta biblioteca.
        </p>
      </header>
      {msg.texto && <p className={msg.error ? 'mensaje error' : 'mensaje'} role={msg.error ? 'alert' : 'status'}>{msg.texto}</p>}

      <div className="modelos-rejilla">
        <aside className="panel panel-modelos" aria-label="Lista de modelos">
          <h3><span className="num-panel">1</span> Modelos</h3>
          <h4>Modelos base</h4>
          <ul className="lista-modelos">{base.map(fila)}</ul>
          <h4>Mis perfiles</h4>
          {propios.length === 0 ? <p className="tenue">Aún no tienes perfiles. Elige un modelo y crea el tuyo.</p> : <ul className="lista-modelos">{propios.map(fila)}</ul>}
          <button type="button" className="boton primario ancho-total" onClick={() => void desdeCero()}>+ Nuevo modelo desde cero</button>
          <button type="button" className="boton ancho-total" disabled={!actual} onClick={() => actual && void copiar(actual, true)}>Copiar el elegido como mío</button>
        </aside>

        {actual && mapa && (
          <div className="panel panel-detalle">
            <div className="det-cab">
              <div>
                <h3><span className="num-panel">2</span> {actual.nombre} <span className={actual.propio ? 'insignia propia' : 'insignia'}>{actual.propio ? 'Tu perfil' : 'Modelo base'}</span></h3>
                <p className="tenue">{actual.descripcion || 'Sin descripción.'}</p>
              </div>
              <div className="acciones">
                {actual.propio ? (
                  <>
                    <button type="button" className="boton primario" onClick={() => setEditando(actual)}>✎ Editar fórmulas</button>
                    <button type="button" className="boton" onClick={() => void copiar(actual, false)}>Duplicar</button>
                    <button type="button" className="boton peligro-suave" onClick={() => void borrar(actual)}>Eliminar</button>
                  </>
                ) : (
                  <button type="button" className="boton primario" onClick={() => void copiar(actual, true)}>✎ Crear mi perfil con este modelo</button>
                )}
              </div>
            </div>

            <PanelFormulas modelo={actual} simple={simple} />

            <div className="resumen-precio">
              <h4><span className="num-panel">3</span> Cómo se llega al precio</h4>
              {simple ? (
                <p>El <strong>precio unitario</strong> es el costo directo más cada concepto de la lista (su porcentaje se aplica sobre lo que dice «Se calcula sobre»), redondeado a <strong>{actual.decimales}</strong> decimales.</p>
              ) : (
                <p>
                  El <strong>precio unitario</strong> es la suma de los totales de cada sección
                  ({actual.secciones.map((s) => mapa.get(s.codigo)?.letra).filter(Boolean).join(' + ') || '—'}), redondeado a <strong>{actual.decimales}</strong> decimales.
                  {actual.secciones.some((s) => s.pasos.length > 0) && <> Cada porcentaje se aplica sobre la suma de las letras de su fórmula; por ejemplo{' '}
                    {(() => {
                      const p = actual.secciones.flatMap((s) => s.pasos).find((x) => x.activo);
                      return p ? <strong>{mapa.get(p.codigo)?.letra} = {Number(p.porcentaje).toLocaleString('es-BO')} % de {formulaTexto(p.base, mapa)}</strong> : null;
                    })()}.</>}
                </p>
              )}
              {actual.nota && <p className="tenue nota">{actual.nota}</p>}
              {!actual.propio && <p className="tenue">Este es un modelo base, así que aquí solo se mira. Para cambiar porcentajes, crea tu propio modelo con el botón de arriba.</p>}
            </div>
          </div>
        )}
      </div>

      {editando && <EditorModelo perfil={editando} modo={modo} onModo={setModo} onGuardado={() => onCambio()} onCerrar={() => setEditando(null)} />}
    </section>
  );
}
