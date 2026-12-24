import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import { esCalculada, esNumerica, TIPOS_COLUMNA, tipoCompatible } from '../columnas';
import type { ColorRegla, ColumnaOut, ConfigColumna, ReglaColor, TipoColumna, TotalColumna } from '../types';
import { EditorFormula } from './EditorFormula';
import { EditorReglas } from './EditorReglas';
import { FiltroColumna } from './FiltroColumna';
import { operadoresDe } from '../reglas';
import { filtroActivo, type Filtro, type Orden } from '../vista';
import { Ventana } from './Ventana';
import { useAjusteCabecera, type Ajustes } from './AjusteCabecera';
import { agrupar, COLUMNAS_ANALISIS, COMPOSICION_B2, COMPOSICION_B2_PARCIAL, soloVisibles, type ColTabla, type Integrada } from '../vistaColumnas';
import type { Comodidad } from '../inmovilizar';
import './columnas.css';

export const ANCHO_DEFECTO: Record<TipoColumna, number> = {
  texto: 160, texto_largo: 260, numero: 110, moneda: 120, porcentaje: 100, fecha: 130, casilla: 90, lista: 150, formula: 130, enlace: 200, multiple: 180,
};
export const anchoDe = (c: ColumnaOut) => c.config.ancho ?? ANCHO_DEFECTO[c.tipo];

/**
 * Menú desplegable. Se dibuja en el <body> con posición fija: la caja de la tabla tiene scroll y recortaría un menú normal.
 * Se cierra con Esc, al hacer clic fuera o al desplazar la pantalla.
 */
function MenuFlotante({ ancla, onCerrar, alinear = 'izquierda', children }: {
  ancla: RefObject<HTMLElement>; onCerrar: () => void; alinear?: 'izquierda' | 'derecha'; children: ReactNode;
}) {
  const caja = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);

  useLayoutEffect(() => {
    const r = ancla.current?.getBoundingClientRect();
    const el = caja.current;
    if (!r || !el) return;
    // El tema escala toda la página con CSS «zoom»: las medidas de getBoundingClientRect (en pantalla) y la posición fija (en píxeles
    // de la página) no están en la misma escala. Se calibra con el propio navegador: se coloca el menú en 100 y se mide dónde cae.
    el.style.top = '100px';
    el.style.left = '100px';
    const escala = el.getBoundingClientRect().left / 100 || 1;
    const ancho = el.getBoundingClientRect().width;
    const izq = alinear === 'derecha' ? r.right - ancho : r.left;
    // Normalmente va debajo del botón; si no cabe en la pantalla, va encima, o pegado al borde inferior (antes se salía por abajo).
    const alto = el.getBoundingClientRect().height;
    let arriba = r.bottom + 4;
    if (arriba + alto > window.innerHeight - 8) arriba = r.top - 4 - alto >= 8 ? r.top - 4 - alto : Math.max(8, window.innerHeight - alto - 8);
    setPos({ top: arriba / escala, left: Math.max(8, Math.min(izq, window.innerWidth - ancho - 8)) / escala });
  }, [ancla, alinear]);

  useEffect(() => {
    const fuera = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!caja.current?.contains(t) && !ancla.current?.contains(t)) onCerrar();
    };
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') { onCerrar(); ancla.current?.focus(); } };
    const mover = (e: Event) => { if (!caja.current?.contains(e.target as Node)) onCerrar(); };
    // Solo si cambia el ANCHO: en el teléfono, al salir el teclado (p. ej. en el buscador) cambia el alto y el menú no debe cerrarse.
    const anchoInicial = window.innerWidth;
    const redimensionada = () => { if (window.innerWidth !== anchoInicial) onCerrar(); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    window.addEventListener('resize', redimensionada);
    window.addEventListener('scroll', mover, true);
    return () => {
      document.removeEventListener('mousedown', fuera);
      document.removeEventListener('keydown', tecla);
      window.removeEventListener('resize', redimensionada);
      window.removeEventListener('scroll', mover, true);
    };
  }, [ancla, onCerrar]);

  return createPortal(
    <div ref={caja} className="menu-flotante" role="menu" style={{ top: pos?.top ?? 0, left: pos?.left ?? 0, visibility: pos ? 'visible' : 'hidden' }}>
      {children}
    </div>,
    document.body,
  );
}

// ---- Menú «Columnas» de la barra del presupuesto -------------------------------------------------------------------------------------

interface MenuColumnasProps {
  comodidad: Comodidad;
  onComodidad: (c: Comodidad) => void;
  todas: ColTabla[]; // todas las columnas (también las ocultas) en el orden de la tabla
  ocupado: boolean;
  onNueva: () => void;
  onConjuntos: () => void;
  onVistas: () => void;
  onAlternar: (id: string, visible: boolean) => void;
  onMover: (id: string, direccion: 'izquierda' | 'derecha') => void;
  onMostrarTodas: () => void;
  onMostrarGrupo: (ids: string[]) => void;
  onRestablecer: () => void;
}

const tituloDe = (c: ColTabla) => (c.propia ? c.col.titulo : c.def.titulo);

/** Botón «Columnas»: elige cuáles se ven y en qué orden (las del presupuesto, las de costos y las tuyas), y crea una nueva. Vale para este proyecto. */
export function MenuColumnas({ comodidad, onComodidad, todas, ocupado, onNueva, onConjuntos, onVistas, onAlternar, onMover, onMostrarTodas, onMostrarGrupo, onRestablecer }: MenuColumnasProps) {
  const [abierto, setAbierto] = useState(false);
  const boton = useRef<HTMLButtonElement>(null);
  const cerrar = useCallback(() => setAbierto(false), []);
  const mostradas = todas.filter((c) => c.visible).length;
  const [modo, setModo] = useState<'elegir' | 'ordenar'>('elegir');
  const [busqueda, setBusqueda] = useState('');
  const [plegados, setPlegados] = useState<Record<string, boolean>>({}); // lo que la persona abrió o cerró a mano
  const grupos = agrupar(todas, busqueda);
  const visibles = soloVisibles(todas);
  const estaAbierto = (g: (typeof grupos)[number]) => !!busqueda.trim()
    || (plegados[g.id] ?? (g.id === 'presupuesto' || g.id === 'analisis' || g.id === 'obra' || g.id === 'propias' || g.columnas.some((c) => c.visible)));
  return (
    <>
      <button ref={boton} type="button" className="boton" aria-haspopup="menu" aria-expanded={abierto}
              title="Elige qué columnas ver y en qué orden: mano de obra, materiales, costos parciales, las tuyas…"
              onClick={() => setAbierto((a) => !a)}>
        Columnas ({mostradas}/{todas.length}) ▾
      </button>
      {abierto && (
        <MenuFlotante ancla={boton} onCerrar={cerrar}>
          <div className="menu-pestanas" role="group" aria-label="Qué hacer con las columnas">
            <button type="button" className="boton chico" aria-pressed={modo === 'elegir'} onClick={() => setModo('elegir')}>Elegir</button>
            <button type="button" className="boton chico" aria-pressed={modo === 'ordenar'} onClick={() => setModo('ordenar')}>Ordenar ({visibles.length})</button>
          </div>
          {modo === 'elegir' ? (
            <>
              <input type="search" className="campo filtro-campo" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Buscar columna" aria-label="Buscar columna" />
              <div className="menu-herramientas">
                <button type="button" role="menuitem" className="boton chico" disabled={ocupado} onClick={onMostrarTodas}>Mostrar todas</button>
                <button type="button" role="menuitem" className="boton chico" disabled={ocupado} title="Las seis secciones de la hoja B-2, por unidad: materiales, mano de obra, equipo, gastos generales, utilidad e impuestos. Suman el precio unitario."
                        onClick={() => onMostrarGrupo(COMPOSICION_B2)}>Composición B-2</button>
                <button type="button" role="menuitem" className="boton chico" disabled={ocupado} title="Las mismas seis secciones multiplicadas por la cantidad de cada ítem, con total por módulo y del proyecto."
                        onClick={() => onMostrarGrupo(COMPOSICION_B2_PARCIAL)}>B-2 parcial</button>
                <button type="button" role="menuitem" className="boton chico" disabled={ocupado} title="Incidencia en el módulo y en el proyecto, acumulado y clase ABC."
                        onClick={() => onMostrarGrupo(COLUMNAS_ANALISIS)}>Pareto</button>
                <button type="button" role="menuitem" className="boton chico" disabled={ocupado} title="Las seis de siempre, sin las demás. Tus columnas no se tocan."
                        onClick={onRestablecer}>Restablecer</button>
              </div>
              <hr />
              {grupos.length === 0 && <p className="menu-nota">Ninguna columna se llama así.</p>}
              {grupos.map((g) => (
                <div key={g.id} role="group" aria-label={g.titulo}>
                  <button type="button" className="menu-grupo" aria-expanded={estaAbierto(g)} onClick={() => setPlegados({ ...plegados, [g.id]: !estaAbierto(g) })}>
                    <span>{estaAbierto(g) ? '▾' : '▸'} {g.titulo}</span>
                    <small>{g.columnas.filter((c) => c.visible).length}/{g.columnas.length}</small>
                  </button>
                  {estaAbierto(g) && g.columnas.map((c) => (
                    <label key={c.id} className="menu-opcion" role="menuitemcheckbox" aria-checked={c.visible} title={c.propia ? 'Columna tuya' : c.def.ayuda}>
                      <input type="checkbox" checked={c.visible} disabled={ocupado || (!c.propia && !c.def.ocultable)} onChange={(e) => onAlternar(c.id, e.target.checked)} />
                      <span>{tituloDe(c)}</span>
                    </label>
                  ))}
                </div>
              ))}
              <p className="menu-nota">Vale para este proyecto. Tus columnas son auxiliares: no cambian ningún precio y no salen en el Formulario B-1.</p>
            </>
          ) : (
            <>
              <p className="menu-nota">El orden de las columnas que se ven. También puedes arrastrar sus encabezados.</p>
              {visibles.map((c, i) => (
                <div key={c.id} className="menu-columna">
                  <span className="menu-opcion">{tituloDe(c)}</span>
                  <span className="menu-flechas">
                    <button type="button" role="menuitem" aria-label={`Subir ${tituloDe(c)}`} title="Subir un lugar" disabled={ocupado || i === 0} onClick={() => onMover(c.id, 'izquierda')}>▲</button>
                    <button type="button" role="menuitem" aria-label={`Bajar ${tituloDe(c)}`} title="Bajar un lugar" disabled={ocupado || i === visibles.length - 1} onClick={() => onMover(c.id, 'derecha')}>▼</button>
                  </span>
                </div>
              ))}
            </>
          )}
          <div className="menu-comodidad">
            <label>Fijas hasta
              <select className="campo" value={comodidad.hasta ?? ''} onChange={(e) => onComodidad({ ...comodidad, hasta: e.target.value || null })}>
                <option value="">Automático</option>
                {visibles.map((c) => <option key={c.id} value={c.id}>{tituloDe(c)}</option>)}
              </select>
            </label>
            <label>Alto de filas
              <select className="campo" value={comodidad.densidad} onChange={(e) => onComodidad({ ...comodidad, densidad: e.target.value as Comodidad['densidad'] })}>
                <option value="compacta">Compacta</option>
                <option value="normal">Normal</option>
                <option value="amplia">Amplia</option>
              </select>
            </label>
          </div>
          <button type="button" role="menuitem" className="menu-opcion menu-nueva" disabled={ocupado} onClick={() => { cerrar(); onVistas(); }}>Vistas guardadas…</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={() => { cerrar(); onNueva(); }}>＋ Nueva columna…</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={() => { cerrar(); onConjuntos(); }}>Conjuntos guardados…</button>
        </MenuFlotante>
      )}
    </>
  );
}

// ---- Encabezado de una columna propia -----------------------------------------------------------------------------------------------

interface EncabezadoProps {
  columna: ColumnaOut;
  primera: boolean;
  ultima: boolean;
  ocupado: boolean;
  onEditar: () => void;
  onDuplicar: () => void;
  onInsertar: (lado: 'izquierda' | 'derecha') => void;
  onMover: (direccion: 'izquierda' | 'derecha') => void;
  onOcultar: () => void;
  onBorrar: () => void;
  orden: Orden['dir'] | null; // cómo está ordenando esta columna la vista
  filtro: Filtro | undefined;
  onOrdenar: (dir: Orden['dir'] | null) => void;
  onFiltrar: (f: Filtro | undefined) => void;
  ajustes: Ajustes;
}

export function EncabezadoColumna({ columna, primera, ultima, ocupado, onDuplicar, onInsertar, onEditar, onMover, onOcultar, onBorrar, orden, filtro, onOrdenar, onFiltrar, ajustes }: EncabezadoProps) {
  const [abierto, setAbierto] = useState(false);
  const boton = useRef<HTMLButtonElement>(null);
  const cerrar = useCallback(() => setAbierto(false), []);
  const accion = (f: () => void) => () => { cerrar(); f(); };
  const aj = useAjusteCabecera(ajustes, columna.titulo);
  return (
    <th {...aj.celda} data-columna={ajustes.id} className={`col-extra${esNumerica(columna.tipo) || esCalculada(columna) ? ' num' : ''}${columna.config.color ? ` cab-${columna.config.color}` : ''} ${aj.claseSoltar}`}
        style={aj.estilo(anchoDe(columna))}>
      <div className="col-extra-cab">
        <span {...aj.asa} className="col-extra-titulo" title={[esCalculada(columna) ? `${columna.titulo} = ${columna.config.formula ?? ''}` : columna.titulo, columna.config.descripcion].filter(Boolean).join('\n')}>
          {esCalculada(columna) && <i className="marca-fx" aria-label="Columna calculada">ƒx</i>}{columna.titulo}
          {orden && <span className="marca-vista" aria-label={orden === 'asc' ? 'Ordenada de menor a mayor' : 'Ordenada de mayor a menor'}> {orden === 'asc' ? '▲' : '▼'}</span>}
          {filtroActivo(filtro) && <span className="marca-vista" aria-label="Filtrada"> ⏷</span>}
        </span>
        <button ref={boton} type="button" className="col-menu-boton" aria-haspopup="menu" aria-expanded={abierto}
                aria-label={`Opciones de la columna ${columna.titulo}`} onClick={() => setAbierto((a) => !a)}>⋯</button>
      </div>
      {aj.tirador}
      {abierto && (
        <MenuFlotante ancla={boton} onCerrar={cerrar} alinear="derecha">
          <button type="button" role="menuitem" className="menu-opcion" onClick={accion(() => onOrdenar(orden === 'asc' ? null : 'asc'))}>{orden === 'asc' ? '✓ ' : ''}Ordenar de menor a mayor (A→Z)</button>
          <button type="button" role="menuitem" className="menu-opcion" onClick={accion(() => onOrdenar(orden === 'desc' ? null : 'desc'))}>{orden === 'desc' ? '✓ ' : ''}Ordenar de mayor a menor (Z→A)</button>
          <FiltroColumna columna={columna} filtro={filtro} onFiltrar={onFiltrar} />
          <hr />
          <button type="button" role="menuitem" className="menu-opcion" onClick={accion(onEditar)}>{esCalculada(columna) ? 'Editar fórmula…' : 'Editar columna…'}</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(onDuplicar)}>Duplicar columna</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(() => onInsertar('izquierda'))}>＋ Insertar columna a la izquierda</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(() => onInsertar('derecha'))}>＋ Insertar columna a la derecha</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || primera} onClick={accion(() => onMover('izquierda'))}>← Mover a la izquierda</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || ultima} onClick={accion(() => onMover('derecha'))}>Mover a la derecha →</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(onOcultar)}>Ocultar columna</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(() => void ajustes.onAncho(null))}>Ancho automático</button>
          <hr />
          <button type="button" role="menuitem" className="menu-opcion peligro" disabled={ocupado} onClick={accion(onBorrar)}>Borrar columna…</button>
        </MenuFlotante>
      )}
    </th>
  );
}

// ---- Encabezado de una columna integrada (N°, Unidad, Precio, Mano de obra…) ---------------------------------------------------------

interface EncabezadoIntegradaProps {
  def: Integrada;
  titulo: string; // el rótulo tal como se muestra (el Total lleva el símbolo de la moneda)
  primera: boolean;
  ultima: boolean;
  ocupado: boolean;
  onMover: (direccion: 'izquierda' | 'derecha') => void;
  onInsertar: (lado: 'izquierda' | 'derecha') => void;
  onOcultar: () => void;
  campo: ColumnaOut; // la «columna virtual» con la que se filtra y ordena (vistaColumnas.ts → columnaFiltrable)
  orden: Orden['dir'] | null;
  filtro: Filtro | undefined;
  onOrdenar: (dir: Orden['dir'] | null) => void;
  onFiltrar: (f: Filtro | undefined) => void;
  className?: string;
  style?: CSSProperties;
  ancho?: number; // el que eligió la persona
  ajustes: Ajustes;
}

/** Encabezado de una columna que trae la aplicación: lleva un menú para moverla u ocultarla (no se edita ni se borra). */
export function EncabezadoIntegrada({ def, titulo, primera, ultima, ocupado, onInsertar, onMover, onOcultar, campo, orden, filtro, onOrdenar, onFiltrar, className, style, ancho, ajustes }: EncabezadoIntegradaProps) {
  const [abierto, setAbierto] = useState(false);
  const boton = useRef<HTMLButtonElement>(null);
  const cerrar = useCallback(() => setAbierto(false), []);
  const accion = (f: () => void) => () => { cerrar(); f(); };
  const aj = useAjusteCabecera(ajustes, def.titulo);
  return (
    <th {...aj.celda} data-columna={ajustes.id} className={`${def.numerica ? 'num ' : ''}${def.grupo !== 'presupuesto' ? 'col-costo ' : ''}${className ?? ''} ${aj.claseSoltar}`.trim()}
        style={{ ...style, ...aj.estilo(ancho) }} title={def.ayuda}>
      <div className="col-cab">
        <span {...aj.asa} className="col-extra-titulo">
          {titulo}
          {orden && <span className="marca-vista" aria-label={orden === 'asc' ? 'Ordenada de menor a mayor' : 'Ordenada de mayor a menor'}> {orden === 'asc' ? '▲' : '▼'}</span>}
          {filtroActivo(filtro) && <span className="marca-vista" aria-label="Filtrada"> ⏷</span>}
        </span>
        <button ref={boton} type="button" className="col-menu-boton" aria-haspopup="menu" aria-expanded={abierto}
                aria-label={`Opciones de la columna ${def.titulo}`} onClick={() => setAbierto((a) => !a)}>⋯</button>
      </div>
      {aj.tirador}
      {abierto && (
        <MenuFlotante ancla={boton} onCerrar={cerrar} alinear="derecha">
          <button type="button" role="menuitem" className="menu-opcion" onClick={accion(() => onOrdenar(orden === 'asc' ? null : 'asc'))}>{orden === 'asc' ? '✓ ' : ''}Ordenar de menor a mayor (A→Z)</button>
          <button type="button" role="menuitem" className="menu-opcion" onClick={accion(() => onOrdenar(orden === 'desc' ? null : 'desc'))}>{orden === 'desc' ? '✓ ' : ''}Ordenar de mayor a menor (Z→A)</button>
          <FiltroColumna columna={campo} filtro={filtro} onFiltrar={onFiltrar} />
          <hr />
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || primera} onClick={accion(() => onMover('izquierda'))}>← Mover a la izquierda</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || ultima} onClick={accion(() => onMover('derecha'))}>Mover a la derecha →</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || !def.ocultable} onClick={accion(onOcultar)}>Ocultar columna</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado || !ancho} onClick={accion(() => void ajustes.onAncho(null))}>Ancho automático</button>
          <hr />
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(() => onInsertar('izquierda'))}>＋ Insertar columna a la izquierda</button>
          <button type="button" role="menuitem" className="menu-opcion" disabled={ocupado} onClick={accion(() => onInsertar('derecha'))}>＋ Insertar columna a la derecha</button>
          {!def.ocultable && <p className="menu-nota tenue">Esta columna siempre se ve: ahí están las acciones de cada ítem.</p>}
        </MenuFlotante>
      )}
    </th>
  );
}

// ---- Ventana para crear o editar una columna ---------------------------------------------------------------------------------------------

export interface DatosColumna { titulo: string; tipo: TipoColumna; config: ConfigColumna }

interface VentanaProps {
  proyectoId: number;
  columnas: ColumnaOut[]; // las columnas del proyecto (el editor de fórmulas las ofrece para citarlas)
  inicial?: ColumnaOut; // sin ella, se crea una columna nueva
  onGuardar: (d: DatosColumna) => Promise<void>; // rechaza con el mensaje de la API si algo no es válido
  onCerrar: () => void;
}

const ANCHOS = [{ v: 90, t: 'Angosta' }, { v: 140, t: 'Mediana' }, { v: 220, t: 'Ancha' }, { v: 320, t: 'Muy ancha' }];

export function VentanaColumna({ proyectoId, columnas, inicial, onGuardar, onCerrar }: VentanaProps) {
  const editando = inicial !== undefined;
  const [titulo, setTitulo] = useState(inicial?.titulo ?? '');
  const [tipo, setTipo] = useState<TipoColumna>(inicial?.tipo ?? 'texto');
  const [decimales, setDecimales] = useState(inicial?.config.decimales ?? 2);
  const [total, setTotal] = useState<TotalColumna>(inicial?.config.total ?? 'suma');
  const [opciones, setOpciones] = useState((inicial?.config.opciones ?? []).join('\n'));
  const [ancho, setAncho] = useState<number | ''>(inicial?.config.ancho ?? '');
  const [formula, setFormula] = useState(inicial?.config.formula ?? '');
  const [formato, setFormato] = useState<'numero' | 'moneda' | 'porcentaje'>(inicial?.config.formato ?? 'numero');
  const [formulaValida, setFormulaValida] = useState(inicial?.tipo === 'formula');
  const [reglas, setReglas] = useState<ReglaColor[]>(inicial?.config.reglas ?? []);
  const [descripcion, setDescripcion] = useState(inicial?.config.descripcion ?? '');
  const [unidad, setUnidad] = useState(inicial?.config.unidad ?? '');
  const [color, setColor] = useState<ColorRegla | ''>(inicial?.config.color ?? '');
  const [exportar, setExportar] = useState(inicial?.config.exportar !== false);
  const conUnidad = tipo === 'numero' || tipo === 'moneda' || (tipo === 'formula' && formato !== 'porcentaje');
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  const ayuda = TIPOS_COLUMNA.find((t) => t.valor === tipo)?.ayuda ?? '';
  const bloqueaTipo = (t: TipoColumna) => editando && inicial.en_uso > 0 && !tipoCompatible(inicial.tipo, t);
  const conOpciones = tipo === 'lista' || tipo === 'multiple';
  const listaVacia = conOpciones && opciones.split('\n').every((o) => !o.trim());
  const valido = titulo.trim() !== '' && !listaVacia && (tipo !== 'formula' || (formula.trim() !== '' && formulaValida));

  function cambiarTipo(nuevo: TipoColumna) {
    setTipo(nuevo);
    setReglas(tipoCompatible(tipo, nuevo) ? reglas : []);
    if (!editando) setTotal(nuevo === 'porcentaje' || nuevo === 'formula' ? 'ninguno' : 'suma');
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!valido || guardando) return;
    const config: ConfigColumna = { ancho: ancho === '' ? ANCHO_DEFECTO[tipo] : ancho, descripcion, color, exportar, unidad: conUnidad ? unidad : '' };
    if (esNumerica(tipo)) Object.assign(config, { decimales, total });
    if (tipo === 'formula') Object.assign(config, { formula, formato, decimales, total });
    config.reglas = reglas.filter((r) => operadoresDe({ tipo }).includes(r.op)); // [] quita las que había
    if (conOpciones) config.opciones = opciones.split('\n').map((o) => o.trim()).filter(Boolean);
    try {
      setError('');
      setGuardando(true);
      await onGuardar({ titulo: titulo.trim(), tipo, config });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setGuardando(false);
    }
  }

  const camposNumericos = (
    <div className="fila-dos">
      <label>Decimales
        <select className="campo" value={decimales} onChange={(e) => setDecimales(Number(e.target.value))}>
          {[0, 1, 2, 3, 4, 5, 6].map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
      </label>
      <label>Total al pie y por módulo
        <select className="campo" value={total} onChange={(e) => setTotal(e.target.value as TotalColumna)}>
          <option value="ninguno">Sin total</option>
          <option value="suma">Suma</option>
          <option value="promedio">Promedio</option>
          <option value="minimo">El menor</option>
          <option value="maximo">El mayor</option>
          <option value="contar">Cuántos hay</option>
        </select>
      </label>
    </div>
  );

  const pie = (
    <>
      <button type="submit" form="form-columna" className="boton primario" disabled={!valido || guardando}>{editando ? 'Guardar cambios' : 'Crear columna'}</button>
      <button type="button" className="boton" onClick={onCerrar}>Cancelar</button>
    </>
  );

  return (
    <Ventana titulo={editando ? `Editar columna · ${inicial.titulo}` : 'Nueva columna'} navegar={false} pie={pie} onCerrar={onCerrar}>
      <form id="form-columna" className="form-columna" onSubmit={enviar}>
        <label>Nombre de la columna *
          <input className="campo" value={titulo} onChange={(e) => setTitulo(e.target.value)} maxLength={80} autoFocus required placeholder="Ej.: Proveedor, Observaciones, Costo real" />
        </label>
        <label>Tipo de dato
          <select className="campo" value={tipo} onChange={(e) => cambiarTipo(e.target.value as TipoColumna)}>
            {TIPOS_COLUMNA.map((t) => <option key={t.valor} value={t.valor} disabled={bloqueaTipo(t.valor)}>{t.titulo}</option>)}
          </select>
          <span className="tenue nota">{ayuda}</span>
          {editando && inicial.en_uso > 0 && (
            <span className="tenue nota">Ya tiene {inicial.en_uso} {inicial.en_uso === 1 ? 'valor' : 'valores'}: solo puedes cambiar a un tipo compatible (texto ↔ texto largo, número ↔ monto ↔ porcentaje).</span>
          )}
        </label>
        {tipo === 'formula' && (
          <EditorFormula proyectoId={proyectoId} columnaId={inicial?.id} titulo={titulo.trim()} columnas={columnas} formula={formula} onFormula={setFormula}
                         formato={formato} decimales={decimales} onValida={setFormulaValida}>
            <label>Cómo se muestra el resultado
              <select className="campo" value={formato} onChange={(e) => setFormato(e.target.value as 'numero' | 'moneda' | 'porcentaje')}>
                <option value="numero">Número</option>
                <option value="moneda">Monto (dinero)</option>
                <option value="porcentaje">Porcentaje (12,5 se ve «12,50 %»)</option>
              </select>
              <span className="tenue nota">Solo cambia cómo se ve un resultado numérico; un texto o un Sí/No se muestran tal cual. Un porcentaje se calcula en puntos: 12,5 significa 12,5 %.</span>
            </label>
            {camposNumericos}
          </EditorFormula>
        )}
        {editando && inicial.tipo === 'formula' && tipo !== 'formula' && (
          <p className="mensaje aviso">Al cambiar el tipo se pierde la fórmula de esta columna.</p>
        )}
        {esNumerica(tipo) && camposNumericos}
        {conOpciones && (
          <label>Opciones (una por línea) *
            <textarea className="campo" rows={5} value={opciones} onChange={(e) => setOpciones(e.target.value)} placeholder={'Pendiente\nCotizado\nComprado'} />
            {editando && <span className="tenue nota">No puedes quitar una opción que algún ítem esté usando.</span>}
          </label>
        )}
        <EditorReglas tipo={tipo} reglas={reglas} onCambiar={setReglas} />
        <label>Descripción (opcional)
          <input className="campo" value={descripcion} onChange={(e) => setDescripcion(e.target.value)} maxLength={200} placeholder="Aparece al pasar el mouse sobre el encabezado" />
        </label>
        <div className="fila-dos">
          {conUnidad && (
            <label>Unidad (opcional)
              <input className="campo" value={unidad} onChange={(e) => setUnidad(e.target.value)} maxLength={12} placeholder="kg, m², h" />
            </label>
          )}
          <label>Color del encabezado
            <select className="campo" value={color} onChange={(e) => setColor(e.target.value as ColorRegla | '')}>
              <option value="">Sin color</option>
              {(['rojo', 'naranja', 'amarillo', 'verde', 'azul', 'gris'] as const).map((c) => <option key={c} value={c}>{c[0].toUpperCase() + c.slice(1)}</option>)}
            </select>
          </label>
        </div>
        <label>Ancho de la columna
          <select className="campo" value={ancho} onChange={(e) => setAncho(e.target.value === '' ? '' : Number(e.target.value))}>
            <option value="">Según el tipo</option>
            {ancho !== '' && !ANCHOS.some((a) => a.v === ancho) && <option value={ancho}>{ancho} px</option>}
            {ANCHOS.map((a) => <option key={a.v} value={a.v}>{a.t}</option>)}
          </select>
        </label>
        <label className="casilla-exportar"><input type="checkbox" checked={exportar} onChange={(e) => setExportar(e.target.checked)} /> Incluir en Excel y PDF</label>
        {error && <p className="mensaje error" role="alert">{error}</p>}
      </form>
    </Ventana>
  );
}
