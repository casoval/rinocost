import { useCinta, type ComandoCinta } from '../cintaContexto';
import { createContext, useContext, useEffect, useRef, useState, type MutableRefObject } from 'react';
import { api, mensajeDe } from '../api';
import type { DisenoDef, DisenoOut, OrientacionElegida, PapelFormulario, ProyectoResumen } from '../types';
import { VisorPdf } from './VisorPdf';
import { DISENO_CLASICO, ORIENTACIONES, PAPELES, usePapelFormularios } from './SelectorPapel';
import './diseno.css';
import { confirmar } from '../avisos';

type Ruta = string[];
type Variable = { nombre: string; descripcion: string };

const clonar = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

function leer(def: DisenoDef, ruta: Ruta): unknown {
  return ruta.reduce<unknown>((n, k) => (n as Record<string, unknown>)[k], def);
}

function poner(def: DisenoDef, ruta: Ruta, valor: unknown): DisenoDef {
  const copia = clonar(def) as unknown as Record<string, unknown>;
  let n = copia;
  for (const k of ruta.slice(0, -1)) n = n[k] as Record<string, unknown>;
  n[ruta[ruta.length - 1]] = valor;
  return copia as unknown as DisenoDef;
}

const LETRAS = [
  { valor: 'sans', titulo: 'Arial · limpia (la de siempre)' },
  { valor: 'calibri', titulo: 'Calibri · moderna y compacta' },
  { valor: 'segoe', titulo: 'Segoe UI · clara de pantalla' },
  { valor: 'verdana', titulo: 'Verdana · ancha, muy legible' },
  { valor: 'trebuchet', titulo: 'Trebuchet · humanista' },
  { valor: 'estrecha', titulo: 'Arial Narrow · estrecha, cabe más texto' },
  { valor: 'serif', titulo: 'Times New Roman · de imprenta' },
  { valor: 'georgia', titulo: 'Georgia · serif elegante' },
  { valor: 'palatino', titulo: 'Palatino · serif clásica' },
  { valor: 'mono', titulo: 'Courier New · de máquina de escribir' },
  { valor: 'consolas', titulo: 'Consolas · técnica, cifras alineadas' },
];
const POSICIONES_LOGO = [
  { valor: 'ninguno', titulo: 'Sin logo' }, { valor: 'izquierda', titulo: 'A la izquierda' },
  { valor: 'centro', titulo: 'Al centro' }, { valor: 'derecha', titulo: 'A la derecha' },
];
const TIPOS_MARCA = [{ valor: 'ninguna', titulo: 'Sin marca de agua' }, { valor: 'texto', titulo: 'Un texto' }, { valor: 'logo', titulo: 'El logo' }];

interface ContextoDiseno {
  def: DisenoDef;
  cambiar: (ruta: Ruta, valor: unknown) => void;
  foco: MutableRefObject<{ ruta: Ruta; el: HTMLInputElement } | null>;
}
const Contexto = createContext<ContextoDiseno | null>(null);
function useDiseno(): ContextoDiseno {
  const c = useContext(Contexto);
  if (!c) throw new Error('Los controles de diseño van dentro de <Contexto.Provider>.');
  return c;
}

// Los controles están FUERA de DisenoFormularios a propósito: si se definieran dentro, React los recrearía en cada tecla y el cursor se perdería.
function Texto({ ruta, titulo, ayuda }: { ruta: Ruta; titulo: string; ayuda?: string }) {
  const { def, cambiar, foco } = useDiseno();
  return (
    <label className="dis-campo">{titulo}
      <input type="text" maxLength={160} value={String(leer(def, ruta))} onChange={(e) => cambiar(ruta, e.target.value)}
             onFocus={(e) => { foco.current = { ruta, el: e.currentTarget }; }} />
      {ayuda && <span className="tenue">{ayuda}</span>}
    </label>
  );
}

function Color({ ruta, titulo }: { ruta: Ruta; titulo: string }) {
  const { def, cambiar } = useDiseno();
  return (
    <label className="dis-color">
      <input type="color" value={String(leer(def, ruta))} onChange={(e) => cambiar(ruta, e.target.value.toUpperCase())} />
      <span>{titulo}</span>
    </label>
  );
}

function Numero({ ruta, titulo, min, max, paso, unidad }: { ruta: Ruta; titulo: string; min: number; max: number; paso: number; unidad: string }) {
  const { def, cambiar } = useDiseno();
  const valor = Number(leer(def, ruta));
  return (
    <label className="dis-campo">{titulo}
      <span className="dis-numero">
        <input type="range" min={min} max={max} step={paso} value={valor} onChange={(e) => cambiar(ruta, Number(e.target.value))} />
        <output>{valor.toLocaleString('es-BO')} {unidad}</output>
      </span>
    </label>
  );
}

function Casilla({ ruta, titulo }: { ruta: Ruta; titulo: string }) {
  const { def, cambiar } = useDiseno();
  return (
    <label className="dis-casilla">
      <input type="checkbox" checked={Boolean(leer(def, ruta))} onChange={(e) => cambiar(ruta, e.target.checked)} /> {titulo}
    </label>
  );
}

function Lista({ ruta, titulo, opcs }: { ruta: Ruta; titulo: string; opcs: { valor: string; titulo: string }[] }) {
  const { def, cambiar } = useDiseno();
  return (
    <label className="dis-campo">{titulo}
      <select value={String(leer(def, ruta))} onChange={(e) => cambiar(ruta, e.target.value)}>
        {opcs.map((o) => <option key={o.valor} value={o.valor}>{o.titulo}</option>)}
      </select>
    </label>
  );
}

/** Diseño de los formularios B-1 y B-2: letra, colores, tablas, encabezado, pie, logo, marca de agua y firma.
 *  Con vista previa en vivo (el PDF real) y diseños que se guardan para elegirlos al descargar. */
export function DisenoFormularios({ proyectos, onIrAConfiguracion }: { proyectos: ProyectoResumen[]; onIrAConfiguracion: () => void }) {
  const [opciones, setOpciones] = usePapelFormularios();
  const [seccion, setSeccion] = useState('Letra');
  const [muestra, setMuestra] = useState(true);
  const [disenos, setDisenos] = useState<DisenoOut[]>([]);
  const [variables, setVariables] = useState<Variable[]>([]);
  const [clave, setClave] = useState(opciones.diseno);
  const [def, setDef] = useState<DisenoDef | null>(null);
  const [tieneLogo, setTieneLogo] = useState(true);
  const [nombreNuevo, setNombreNuevo] = useState<string | null>(null);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);

  const [formulario, setFormulario] = useState<'b1' | 'b2' | 'cronograma'>('b1');
  const [proyectoId, setProyectoId] = useState<number | null>(null);
  const [pdfVista, setPdfVista] = useState<Blob | null>(null);
  const [cargandoVista, setCargandoVista] = useState(false);
  const [errorVista, setErrorVista] = useState('');
  const turno = useRef(0);
  const foco = useRef<{ ruta: Ruta; el: HTMLInputElement } | null>(null);

  const elegido = disenos.find((d) => d.clave === clave) ?? null;
  const sucio = !!def && !!elegido && JSON.stringify(def) !== JSON.stringify(elegido.definicion);
  const orientacion = opciones.orientacion === 'horizontal' ? 'horizontal' : 'vertical';

  useEffect(() => {
    let vivo = true;
    Promise.all([api.disenos(), api.empresa()]).then(([r, e]) => {
      if (!vivo) return;
      setDisenos(r.disenos);
      setVariables(r.variables);
      setTieneLogo(e.tiene_logo);
      const inicial = r.disenos.find((d) => d.clave === opciones.diseno) ?? r.disenos.find((d) => d.clave === DISENO_CLASICO) ?? r.disenos[0];
      setClave(inicial.clave);
      setDef(clonar(inicial.definicion));
    }).catch((x) => { if (vivo) setError(mensajeDe(x)); });
    return () => { vivo = false; };
    // solo al abrir la pantalla
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Vista previa: el PDF real con el diseño que se está editando, unos instantes después del último cambio.
  useEffect(() => {
    if (!def) return;
    const mio = ++turno.current;
    setCargandoVista(true);
    const espera = setTimeout(async () => {
      try {
        const blob = await api.vistaPrevia({ definicion: def, formulario, papel: opciones.papel, orientacion, proyecto_id: proyectoId, muestra });
        if (mio !== turno.current) return;
        setPdfVista(new Blob([blob], { type: 'application/pdf' }));
        setErrorVista('');
      } catch (x) {
        if (mio === turno.current) setErrorVista(mensajeDe(x));
      } finally {
        if (mio === turno.current) setCargandoVista(false);
      }
    }, 600);
    return () => clearTimeout(espera);
  }, [def, formulario, opciones.papel, orientacion, proyectoId, muestra]);

  const cambiar = (ruta: Ruta, valor: unknown) => { setDef((d) => (d ? poner(d, ruta, valor) : d)); setAviso(''); };

  async function elegir(nueva: string) {
    if (nueva === clave) return;
    if (sucio && !(await confirmar({ titulo: 'Cambios sin guardar', mensaje: 'Tienes cambios sin guardar en este diseño. ¿Descartarlos?', peligro: true, aceptar: 'Descartar' }))) return;
    const d = disenos.find((x) => x.clave === nueva);
    if (!d) return;
    setClave(nueva); setDef(clonar(d.definicion)); setNombreNuevo(null); setAviso(''); setError('');
  }

  async function guardarCambios() {
    if (!elegido?.propio || elegido.id == null || !def) return;
    try {
      setOcupado(true); setError('');
      const g = await api.actualizarDiseno(elegido.id, elegido.nombre, def);
      setDisenos((l) => l.map((d) => (d.clave === g.clave ? g : d)));
      setAviso(`Cambios guardados en «${g.nombre}».`);
    } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }

  async function guardarComoNuevo(ev: React.FormEvent) {
    ev.preventDefault();
    if (!def || nombreNuevo === null) return;
    try {
      setOcupado(true); setError('');
      const g = await api.crearDiseno(nombreNuevo, def);
      setDisenos((l) => [...l, g]);
      setClave(g.clave); setDef(clonar(g.definicion)); setNombreNuevo(null);
      setOpciones({ ...opciones, diseno: g.clave });  // el diseño recién guardado queda elegido para descargar
      setAviso(`Diseño «${g.nombre}» guardado y elegido para tus descargas.`);
    } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }

  async function eliminar() {
    if (!elegido?.propio || elegido.id == null) return;
    if (!(await confirmar({ titulo: 'Eliminar el diseño', mensaje: `¿Eliminar el diseño «${elegido.nombre}»? Los formularios que ya descargaste no cambian.`, peligro: true, aceptar: 'Eliminar' }))) return;
    try {
      setOcupado(true); setError('');
      await api.borrarDiseno(elegido.id);
      const quedan = disenos.filter((d) => d.clave !== elegido.clave);
      const clasico = quedan.find((d) => d.clave === DISENO_CLASICO) ?? quedan[0];
      setDisenos(quedan); setClave(clasico.clave); setDef(clonar(clasico.definicion));
      if (opciones.diseno === elegido.clave) setOpciones({ ...opciones, diseno: DISENO_CLASICO });
      setAviso('Diseño eliminado.');
    } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }

  function insertarVariable(nombre: string) {
    const f = foco.current;
    if (!f || !def) { setAviso('Haz clic primero en el texto donde quieres insertar la variable.'); return; }
    const v = f.el.value;
    const pos = f.el.selectionStart ?? v.length;
    cambiar(f.ruta, `${v.slice(0, pos)}{${nombre}}${v.slice(pos)}`);
  }

  const zona = (clave_: 'encabezado' | 'pie', titulo: string) => (
    <details className="dis-grupo" open hidden={seccion !== titulo}>
      <summary onClick={(e) => e.preventDefault()}>{titulo}</summary>
      <Casilla ruta={[clave_, 'mostrar']} titulo={`Mostrar el ${titulo.toLowerCase()}`} />
      {def![clave_].mostrar && (
        <>
          <Texto ruta={[clave_, 'izquierda']} titulo="Texto a la izquierda" />
          <Texto ruta={[clave_, 'centro']} titulo="Texto al centro" />
          <Texto ruta={[clave_, 'derecha']} titulo="Texto a la derecha" />
          <Casilla ruta={[clave_, 'linea']} titulo="Línea separadora" />
        </>
      )}
      {clave_ === 'encabezado' && def!.encabezado.mostrar && (
        <>
          <Lista ruta={['logo']} titulo="Logo de la empresa" opcs={POSICIONES_LOGO} />
          {def!.logo !== 'ninguno' && <Numero ruta={['logo_alto_mm']} titulo="Alto del logo" min={6} max={30} paso={1} unidad="mm" />}
          {def!.logo !== 'ninguno' && !tieneLogo && (
            <p className="mensaje">Todavía no subiste tu logo. <button type="button" className="boton chico" onClick={onIrAConfiguracion}>Subirlo en Configuración</button></p>
          )}
          {def!.logo === 'centro' && <p className="tenue">Con el logo al centro no se escribe el texto del centro.</p>}
        </>
      )}
    </details>
  );

  const sinDatos = !def;

  const FORMULARIOS: { id: 'b1' | 'b2' | 'cronograma'; texto: string }[] = [{ id: 'b1', texto: 'Formulario B-1' }, { id: 'b2', texto: 'Formulario B-2' }, { id: 'cronograma', texto: 'Cronograma' }];
  const comandosDiseno: ComandoCinta[] = [
    ...(elegido?.propio ? [{ id: 'guardar', titulo: 'Guardar cambios', icono: 'guardar' as const, destacado: true, deshabilitado: !sucio || ocupado, onClick: () => void guardarCambios() }] : []),
    { id: 'nuevo', titulo: 'Guardar como nuevo', icono: 'duplicar', destacado: !elegido?.propio, deshabilitado: sinDatos || ocupado, ayuda: 'Guardar este diseño con otro nombre', onClick: () => setNombreNuevo(elegido?.propio ? `${elegido.nombre} (copia)` : '') },
    { id: 'descartar', titulo: 'Descartar cambios', icono: 'deshacer', deshabilitado: !sucio, onClick: () => elegido && setDef(clonar(elegido.definicion)) },
    ...(elegido?.propio ? [{ id: 'eliminar', titulo: 'Eliminar', icono: 'papelera' as const, peligro: true, deshabilitado: ocupado, onClick: () => void eliminar() }] : []),
  ];
  useCinta('diseno', 1, [
    { titulo: 'Diseño', comandos: comandosDiseno },
    { titulo: 'Vista previa de', comandos: FORMULARIOS.map((f) => ({ id: `f-${f.id}`, titulo: f.texto, icono: 'documento' as const, activo: formulario === f.id, onClick: () => setFormulario(f.id) })) },
    { titulo: 'Ir a', comandos: [{ id: 'config', titulo: 'Configuración', icono: 'engranaje', onClick: onIrAConfiguracion }] },
  ]);

  return (
    <section aria-labelledby="t-dis" className="diseno">
      <header className="cabecera">
        <div>
          <h2 id="t-dis">Diseño de formularios</h2>
          <p className="tenue">
            Elige la letra, los colores, el encabezado, el pie y la marca de agua del B-1 y del B-2. Lo ves al instante a la derecha.
            Cuando te guste, guárdalo con un nombre y elígelo al descargar. Los datos de tu empresa vienen de{' '}
            <button type="button" className="boton chico" onClick={onIrAConfiguracion}>Configuración</button>.
          </p>
        </div>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}

      <div className="panel dis-barra">
        <label className="dis-campo dis-elegir">Diseño
          <select value={clave} onChange={(e) => elegir(e.target.value)} disabled={sinDatos}>
            <optgroup label="De la app">{disenos.filter((d) => !d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}</optgroup>
            {disenos.some((d) => d.propio) && (
              <optgroup label="Mis diseños">{disenos.filter((d) => d.propio).map((d) => <option key={d.clave} value={d.clave}>{d.nombre}</option>)}</optgroup>
            )}
          </select>
        </label>
        <div className="dis-acciones">
          {elegido?.propio && <button type="button" className="boton primario" onClick={() => void guardarCambios()} disabled={!sucio || ocupado}>Guardar cambios</button>}
          <button type="button" className={elegido?.propio ? 'boton' : 'boton primario'} onClick={() => setNombreNuevo(elegido?.propio ? `${elegido.nombre} (copia)` : '')} disabled={sinDatos || ocupado}>
            Guardar como diseño nuevo…
          </button>
          {sucio && <button type="button" className="boton" onClick={() => elegido && setDef(clonar(elegido.definicion))}>Descartar cambios</button>}
          {elegido?.propio && <button type="button" className="boton peligro" onClick={() => void eliminar()} disabled={ocupado}>Eliminar</button>}
        </div>
        <p className="tenue dis-nota">
          {elegido && !elegido.propio && (elegido.descripcion || 'Diseño de la app.')} {elegido && !elegido.propio && 'Se puede cambiar, pero para conservar tus cambios guárdalos como diseño nuevo.'}
          {elegido?.propio && (sucio ? 'Tienes cambios sin guardar.' : 'Diseño guardado.')}
          {' '}{opciones.diseno === clave
            ? <strong>Es el que se usa al descargar.</strong>
            : <button type="button" className="boton chico" onClick={() => setOpciones({ ...opciones, diseno: clave })} disabled={sucio || !elegido}>Usar este al descargar</button>}
        </p>
        {nombreNuevo !== null && (
          <form className="dis-nombre" onSubmit={(e) => void guardarComoNuevo(e)}>
            <label className="dis-campo">Nombre del diseño nuevo
              <input autoFocus value={nombreNuevo} maxLength={120} onChange={(e) => setNombreNuevo(e.target.value)} placeholder="Ej.: Licitaciones del Estado" />
            </label>
            <button type="submit" className="boton primario" disabled={ocupado || !nombreNuevo.trim()}>Guardar</button>
            <button type="button" className="boton" onClick={() => setNombreNuevo(null)}>Cancelar</button>
          </form>
        )}
      </div>

      <div className="dis-columnas">
        <div className="dis-controles">
          {def && (
            <Contexto.Provider value={{ def, cambiar, foco }}>
              <div className="dis-menu" role="tablist" aria-label="Opciones de diseño">
                {['Letra', 'Colores', 'Tablas y márgenes', 'Encabezado', 'Pie de página', 'Marca de agua', 'Firma'].map((t) => (
                  <button key={t} type="button" role="tab" aria-selected={seccion === t} className={seccion === t ? 'boton chico primario' : 'boton chico'}
                          onClick={() => setSeccion(t)}>{t}</button>
                ))}
              </div>
              <details className="dis-grupo" open hidden={seccion !== 'Letra'}>
                <summary onClick={(e) => e.preventDefault()}>Letra</summary>
                <Lista ruta={['letra']} titulo="Tipo de letra" opcs={LETRAS} />
                <Numero ruta={['tamano']} titulo="Tamaño del texto de las tablas" min={6} max={14} paso={0.5} unidad="pt" />
                <Numero ruta={['tamano_titulo']} titulo="Tamaño de los títulos" min={8} max={22} paso={0.5} unidad="pt" />
                <p className="tenue">Son letras de Windows y Office: si tu equipo no tiene una, el PDF usa una parecida. En Excel, «Arial» usa Calibri, la letra habitual del libro.</p>
              </details>

              <details className="dis-grupo" open hidden={seccion !== 'Colores'}>
                <summary onClick={(e) => e.preventDefault()}>Colores</summary>
                <div className="dis-colores">
                  <Color ruta={['color_principal']} titulo="Bandas y bordes" />
                  <Color ruta={['color_texto_banda']} titulo="Texto de las bandas" />
                  <Color ruta={['color_cabecera_tabla']} titulo="Encabezado de tabla" />
                  <Color ruta={['color_modulo']} titulo="Fila de módulo" />
                  <Color ruta={['color_barra']} titulo="Barras del cronograma" />
                  <Color ruta={['color_texto']} titulo="Texto" />
                  <Color ruta={['color_lineas']} titulo="Líneas" />
                  <Color ruta={['color_fondo_pagina']} titulo="Fondo de la hoja" />
                </div>
                <Casilla ruta={['filas_alternas']} titulo="Filas alternadas (cebra)" />
                {def.filas_alternas && <div className="dis-colores"><Color ruta={['color_fila_alterna']} titulo="Color de la fila alterna" /></div>}
                <p className="tenue">«Bandas y bordes» se ve sobre todo en el B-2; el B-1 usa el color del encabezado de tabla. El fondo de la hoja y las filas alternadas solo se ven en el PDF.</p>
              </details>

              <details className="dis-grupo" open hidden={seccion !== 'Tablas y márgenes'}>
                <summary onClick={(e) => e.preventDefault()}>Tablas y márgenes</summary>
                <Numero ruta={['grosor_lineas']} titulo="Grosor de las líneas" min={0.2} max={2} paso={0.1} unidad="pt" />
                <Numero ruta={['margen_mm']} titulo="Margen de la hoja" min={6} max={30} paso={0.5} unidad="mm" />
              </details>

              {zona('encabezado', 'Encabezado')}
              {zona('pie', 'Pie de página')}

              <details className="dis-grupo" open hidden={seccion !== 'Encabezado' && seccion !== 'Pie de página'}>
                <summary onClick={(e) => e.preventDefault()}>Variables para los textos</summary>
                <p className="tenue">Haz clic en un texto del encabezado, del pie o de la marca de agua y luego en una variable: se inserta donde está el cursor.</p>
                <div className="dis-variables">
                  {variables.map((v) => (
                    <button type="button" key={v.nombre} className="boton chico" title={v.descripcion} onClick={() => insertarVariable(v.nombre)}>{`{${v.nombre}}`}</button>
                  ))}
                </div>
              </details>

              <details className="dis-grupo" open hidden={seccion !== 'Marca de agua'}>
                <summary onClick={(e) => e.preventDefault()}>Marca de agua</summary>
                <Lista ruta={['marca_agua', 'tipo']} titulo="Marca de agua" opcs={TIPOS_MARCA} />
                {def.marca_agua.tipo === 'texto' && <Texto ruta={['marca_agua', 'texto']} titulo="Texto" ayuda="Ej.: BORRADOR, COPIA, {empresa}" />}
                {def.marca_agua.tipo === 'logo' && !tieneLogo && (
                  <p className="mensaje">Necesitas subir tu logo. <button type="button" className="boton chico" onClick={onIrAConfiguracion}>Ir a Configuración</button></p>
                )}
                {def.marca_agua.tipo !== 'ninguna' && (
                  <>
                    {def.marca_agua.tipo === 'texto' && <div className="dis-colores"><Color ruta={['marca_agua', 'color']} titulo="Color del texto" /></div>}
                    <Numero ruta={['marca_agua', 'opacidad']} titulo="Intensidad (más bajo = más tenue)" min={0.03} max={0.6} paso={0.01} unidad="" />
                    <Numero ruta={['marca_agua', 'tamano']} titulo="Tamaño" min={20} max={220} paso={5} unidad="" />
                    <Lista ruta={['marca_agua', 'orientacion']} titulo="Dirección" opcs={[{ valor: 'diagonal', titulo: 'En diagonal' }, { valor: 'horizontal', titulo: 'Horizontal' }]} />
                  </>
                )}
                <p className="tenue">La marca de agua solo se imprime en el PDF.</p>
              </details>

              <details className="dis-grupo" open hidden={seccion !== 'Firma'}>
                <summary onClick={(e) => e.preventDefault()}>Firma</summary>
                <Casilla ruta={['firma']} titulo="Al final del B-1: datos del proponente y espacio para la firma y el sello" />
                <p className="tenue">Usa la empresa y el profesional de Configuración.</p>
              </details>
            </Contexto.Provider>
          )}
        </div>

        <div className="dis-vista">
          <div className="dis-vista-barra">
            <div className="dis-pestanas" role="tablist" aria-label="Formulario de la vista previa">
              {(['b1', 'b2', 'cronograma'] as const).map((f) => (
                <button key={f} type="button" role="tab" aria-selected={formulario === f} className={formulario === f ? 'boton primario chico' : 'boton chico'} onClick={() => setFormulario(f)}>
                  {f === 'cronograma' ? 'Cronograma' : `Formulario ${f.toUpperCase().replace('B', 'B-')}`}
                </button>
              ))}
            </div>
            {formulario === 'cronograma' && <span className="tenue">El cronograma se imprime en horizontal; su papel y escala se eligen en la pantalla del cronograma.</span>}
            <label>Papel{' '}
              <select value={opciones.papel} onChange={(e) => setOpciones({ ...opciones, papel: e.target.value as PapelFormulario })}>
                {PAPELES.map((p) => <option key={p.valor} value={p.valor}>{p.titulo}</option>)}
              </select>
            </label>
            <label>Orientación{' '}
              <select value={opciones.orientacion} onChange={(e) => setOpciones({ ...opciones, orientacion: e.target.value as OrientacionElegida })}>
                {ORIENTACIONES.map((o) => <option key={o.valor} value={o.valor}>{o.titulo}</option>)}
              </select>
            </label>
            <label>Con los datos de{' '}
              <select value={proyectoId ?? ''} onChange={(e) => setProyectoId(e.target.value ? Number(e.target.value) : null)}>
                <option value="">un proyecto de ejemplo (en bolivianos)</option>
                {proyectos.map((p) => <option key={p.id} value={p.id}>{p.nombre}{p.moneda && p.moneda !== 'BOB' ? ` · en ${p.moneda}` : ''}</option>)}
              </select>
            </label>
            {proyectoId != null && (
              <label title="Los totales de la muestra no son los del proyecto">
                <input type="checkbox" checked={muestra} onChange={(e) => setMuestra(e.target.checked)} /> Muestra rápida (pocos ítems)
              </label>
            )}
          </div>
          <div className="dis-marco">
            {pdfVista && <VisorPdf ajusteInicial="pagina" blob={pdfVista} nombre={`vista-previa-${formulario}.pdf`} />}
            {cargandoVista && <span className="dis-cargando" role="status">Actualizando…</span>}
            {!pdfVista && !cargandoVista && !errorVista && <p className="tenue">Cargando el diseño…</p>}
          </div>
          {errorVista && <p className="mensaje error" role="alert">{errorVista}</p>}
        </div>
      </div>
    </section>
  );
}

export { DisenoFormularios as default };
