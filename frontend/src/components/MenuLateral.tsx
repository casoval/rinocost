import { useEffect, useRef, useState } from 'react';
import { useEstilo, useTema, type Estilo, type Tema } from '../tema';
import { BarraCinta, type PestanaCinta } from './BarraCinta';
import { MenuCuenta } from './MenuCuenta';
import { useBarraInferior } from '../barraInferior';
import { useDisposicionMenu, type ModoMenu, type PosicionMenu, type TamanoMenu } from '../menuDisposicion';
import logoClaro from '../assets/logo-claro.png';
import logoOscuro from '../assets/logo-oscuro.png';
import logoModerno from '../assets/logo-alt-oscuro.png';

export type Vista = 'proyectos' | 'nuevo' | 'bibliotecas' | 'modelos' | 'diseno' | 'configuracion' | 'monedas' | 'catalogos' | 'plan' | 'comunidad' | 'admin' | 'asistente';

type Dibujo = 'carpeta' | 'libro' | 'calculo' | 'pincel' | 'engranaje' | 'mas' | 'sol' | 'luna' | 'auto' | 'pantalla'
  | 'izquierda' | 'arriba' | 'fijo' | 'iconos' | 'ocultar' | 'ajustes' | 'expandida' | 'simple' | 'cinta' | 'plan' | 'escudo' | 'comunidad' | 'chispa' | 'externo' | 'moneda';
const TRAZOS: Record<Dibujo, string> = {
  carpeta: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  libro: 'M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11',
  calculo: 'M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM8 7h8M8 12h2M14 12h2M8 16h2M14 16h2',
  pincel: 'M5 4h11a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM17 7h2a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-7v3M10 15h4v6h-4z',
  engranaje: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM19 12l2-1-1-3-2 .5-1.5-1.5.5-2-3-1-1 2h-2l-1-2-3 1 .5 2L6.5 8 4.5 7.5l-1 3 2 1v2l-2 1 1 3 2-.5L8 18.5l-.5 2 3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z',
  mas: 'M12 5v14M5 12h14',
  comunidad: 'M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M10 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM21 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8',
  plan: 'M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM3 10h18M7 15h4',
  externo: 'M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5',
  moneda: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM14.6 9.3C14.2 8.5 13.3 8 12 8c-1.5 0-2.6.8-2.6 1.9 0 2.8 5.2 1.4 5.2 4.2 0 1.1-1.1 1.9-2.6 1.9-1.3 0-2.2-.5-2.6-1.4M12 6.5V8M12 16v1.5',
  escudo: 'M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z',
  chispa: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 16l.7 1.8L21.5 18.5l-1.8.7L19 21l-.7-1.8-1.8-.7 1.8-.7z',
  sol: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4',
  luna: 'M20 14.2A8 8 0 1 1 9.8 4a6.3 6.3 0 0 0 10.2 10.2z',
  auto: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 3v18M12 3a9 9 0 0 1 0 18z',
  pantalla: 'M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM9 20h6M12 17v3',
  izquierda: 'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM9 5v14',
  arriba: 'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM3 10h18',
  fijo: 'M9 4h6l-1 6 3 3H7l3-3zM12 13v7',
  iconos: 'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM7.5 5v14M5.2 9h.01M5.2 12h.01M5.2 15h.01',
  ocultar: 'M3 4v16M8 12h13M16 7l5 5-5 5',
  simple: 'M4 9h16a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z',
  cinta: 'M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM3 8h18M6.5 11.5h3v4h-3zM12 11.5h3v4h-3z',
  expandida: 'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM12 5v14M5.5 9.5h3.5M5.5 12h3.5M5.5 14.5h3.5',
  ajustes: 'M4 7h10M18 7h2M4 17h2M10 17h10M14 4v6M6 14v6',
};

function Icono({ forma }: { forma: Dibujo }) {
  return (
    <svg className="lat-icono" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRAZOS[forma]} />
    </svg>
  );
}

interface Seccion {
  titulo: string;
  nota?: string;
  opciones: { id: Vista; titulo: string; corto?: string; ayuda: string; icono: Dibujo }[];
}

const SECCIONES: Seccion[] = [
  {
    titulo: 'Mis herramientas',
    nota: 'Las usas dentro de tus proyectos',
    opciones: [
      { id: 'bibliotecas', titulo: 'Bibliotecas', ayuda: 'Ítems y materiales propios', icono: 'libro' },
      { id: 'modelos', titulo: 'Modelos de cálculo', ayuda: 'Cómo se calcula el precio', icono: 'calculo' },
      { id: 'asistente', titulo: 'Asistente', ayuda: 'Pregúntale por tus presupuestos', icono: 'chispa' },
    ],
  },
  {
    titulo: 'Ajustes',
    opciones: [
      { id: 'diseno', titulo: 'Diseño de formularios', corto: 'Diseño', ayuda: 'Letras, colores y encabezados', icono: 'pincel' },
      { id: 'catalogos', titulo: 'Catálogos', ayuda: 'Unidades, categorías y equivalencias', icono: 'libro' },
      { id: 'monedas', titulo: 'Monedas', ayuda: 'Dólares, euros… y cotizaciones', icono: 'moneda' },
      { id: 'configuracion', titulo: 'Configuración', ayuda: 'Datos de tu empresa y logo', icono: 'engranaje' },
    ],
  },
];

const TEMAS: { id: Tema; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'auto', texto: 'Auto', icono: 'auto', ayuda: 'Combinado: menú oscuro y contenido claro' },
  { id: 'claro', texto: 'Claro', icono: 'sol', ayuda: 'Todo claro' },
  { id: 'oscuro', texto: 'Oscuro', icono: 'luna', ayuda: 'Todo oscuro' },
  { id: 'sistema', texto: 'Sistema', icono: 'pantalla', ayuda: 'Igual que tu dispositivo' },
];

const ESTILOS: { id: Estilo; texto: string; ayuda: string; muestra: [string, string, string] }[] = [
  { id: 'clasico', texto: 'Clásico', ayuda: 'Sobrio, en azul', muestra: ['#173753', '#EBCB7E', '#F1F3F4'] },
  { id: 'moderno', texto: 'Moderno', ayuda: 'Negro y naranja, más llamativo', muestra: ['#121316', '#FF8A1F', '#F4F3F1'] },
  { id: 'bob', texto: 'Bob', ayuda: 'Bob el Constructor: amarillo casco, azul overol y rayas de obra', muestra: ['#1E5BB8', '#FFC400', '#FFF4C2'] },
  { id: 'plano', texto: 'Plano', ayuda: 'Azul de planos, con cuadrícula y letra técnica', muestra: ['#0A3C78', '#8BD8FF', '#E8F1FB'] },
  { id: 'neon', texto: 'Neón', ayuda: 'Oscuro, con brillo magenta y cian', muestra: ['#0D0820', '#FF2BD6', '#19E3FF'] },
  { id: 'brutal', texto: 'Brutal', ayuda: 'Colores plenos, bordes negros y sombras duras', muestra: ['#B9A1FF', '#FFE14D', '#FF90E8'] },
];

const POSICIONES: { id: PosicionMenu; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'izquierda', texto: 'Izquierda', icono: 'izquierda', ayuda: 'Barra vertical a la izquierda' },
  { id: 'arriba', texto: 'Arriba', icono: 'arriba', ayuda: 'Barra horizontal en la parte superior' },
];

const MODOS: { id: ModoMenu; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'fijo', texto: 'Fijar', icono: 'fijo', ayuda: 'Siempre visible, bloqueado en su sitio' },
  { id: 'auto', texto: 'Ocultar', icono: 'ocultar', ayuda: 'Se esconde y aparece al acercar el mouse al borde de la pantalla' },
];

const BARRAS: { id: 'simple' | 'cinta'; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'simple', texto: 'Simple', icono: 'simple', ayuda: 'Una sola fila con las secciones' },
  { id: 'cinta', texto: 'Cinta', icono: 'cinta', ayuda: 'Pestañas y, debajo, los íconos de cada una (como Word o Excel)' },
];

/** Pestañas de la cinta: las mismas secciones del menú, en versión corta. */
const PESTANAS: (PestanaCinta & { id: Vista })[] = [
  { id: 'nuevo', texto: 'Nuevo proyecto', icono: 'mas', destacada: true },
  { id: 'proyectos', texto: 'Proyectos', icono: 'carpeta' },
  { id: 'bibliotecas', texto: 'Bibliotecas', icono: 'libro' },
  { id: 'modelos', texto: 'Modelos', icono: 'calculo' },
  { id: 'asistente', texto: 'Asistente', icono: 'chispa' },
  { id: 'diseno', texto: 'Diseño', icono: 'pincel' },
  { id: 'catalogos', texto: 'Catálogos', icono: 'libro' },
  { id: 'monedas', texto: 'Monedas', icono: 'moneda' },
  { id: 'configuracion', texto: 'Configuración', icono: 'engranaje' },
];

/** Atajos de la barra superior en el teléfono. */
const ATAJOS_MOVIL: { id: Vista; titulo: string; icono: Dibujo }[] = [
  { id: 'proyectos', titulo: 'Proyectos', icono: 'carpeta' },
  { id: 'nuevo', titulo: 'Nuevo proyecto', icono: 'mas' },
  { id: 'bibliotecas', titulo: 'Bibliotecas', icono: 'libro' },
  { id: 'asistente', titulo: 'Asistente', icono: 'chispa' },
];

/** ¿Cumple la consulta de pantalla? (se actualiza si cambia el tamaño de la ventana) */
function useMedia(consulta: string): boolean {
  const [ok, setOk] = useState(() => window.matchMedia(consulta).matches);
  useEffect(() => {
    const mq = window.matchMedia(consulta);
    const alCambiar = () => setOk(mq.matches);
    mq.addEventListener('change', alCambiar);
    alCambiar();
    return () => mq.removeEventListener('change', alCambiar);
  }, [consulta]);
  return ok;
}

const TAMANOS: { id: TamanoMenu; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'expandida', texto: 'Expandida', icono: 'expandida', ayuda: 'Con íconos y textos' },
  { id: 'iconos', texto: 'Íconos', icono: 'iconos', ayuda: 'Muy delgada, solo símbolos' },
];

interface Props {
  vista: Vista;
  onCambiar: (v: Vista) => void;
  abierto: boolean;
  onAlternar: () => void;
  /** Cuántos proyectos hay (no cuenta las plantillas). */
  total: number;
  /** Lo que está abierto ahora: un proyecto o una plantilla (esta no sale en la lista de proyectos). */
  enEdicion: { nombre: string; plantilla: boolean } | null;
  onInicio: () => void;
}

export function MenuLateral({ vista, onCambiar, abierto, onAlternar, total, enEdicion, onInicio }: Props) {
  const [tema, elegirTema] = useTema();
  const [estilo, elegirEstilo] = useEstilo();
  const [barraInf, elegirBarraInf] = useBarraInferior();
  const { posicion, modo, tamano, cinta, elegirPosicion, elegirModo, elegirTamano, elegirCinta } = useDisposicionMenu();
  const esCinta = useMedia('(min-width:801px)') && posicion === 'arriba' && cinta;

  // Menú oculto: se muestra mientras el mouse esté encima (o el teclado dentro, o el recuadro de ajustes abierto)
  const [visible, setVisible] = useState(false);
  const [foco, setFoco] = useState(false);
  const [ajustes, setAjustes] = useState(false); // recuadro de apariencia y disposición
  const [cuenta, setCuenta] = useState(false); // menú de la cuenta (Mi plan, Administración, Cerrar sesión)
  const expandida = visible || foco || ajustes || cuenta;
  const reloj = useRef<number>();
  const caja = useRef<HTMLElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const pendiente = () => window.clearTimeout(reloj.current);
  const mostrar = () => { pendiente(); setVisible(true); };
  const ocultar = () => { pendiente(); reloj.current = window.setTimeout(() => setVisible(false), 280); };
  useEffect(() => pendiente, []);
  useEffect(() => { if (modo === 'fijo') setVisible(false); }, [modo]);
  useEffect(() => {
    if (!ajustes) return;
    const fuera = (e: MouseEvent) => {
      const n = e.target as Node;
      if (!caja.current?.contains(n) && !panel.current?.contains(n)) setAjustes(false);
    };
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setAjustes(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', tecla); };
  }, [ajustes]);

  /** Al elegir una opción, el menú oculto se vuelve a recoger. */
  function recoger() {
    setAjustes(false);
    if (modo === 'fijo') return;
    pendiente();
    setVisible(false);
  }
  const cambiar = (v: Vista) => { onCambiar(v); recoger(); };
  const inicio = () => { onInicio(); recoger(); };

  /** Pestaña de la cinta: abrir una plantilla cuenta como estar en Bibliotecas. */
  const pestanaActiva: Vista = vista === 'proyectos' && enEdicion?.plantilla ? 'bibliotecas' : vista;
  const irPestana = (id: string) => {
    if (id === 'proyectos') {
      if (vista === 'proyectos' && enEdicion === null) return;
      if (enEdicion && !enEdicion.plantilla) cambiar('proyectos'); else inicio(); // con un proyecto abierto, vuelve a él
      return;
    }
    cambiar(id as Vista);
  };

  const enListado = vista === 'proyectos' && enEdicion === null;
  // Acceso rápido a lo abierto: debajo de «Proyectos» si es un proyecto y debajo de «Bibliotecas» si es una plantilla
  const filaAbierta = enEdicion && (
    <button type="button" className={vista === 'proyectos' ? 'proyecto sub activo' : 'proyecto sub'}
            aria-current={vista === 'proyectos' ? 'page' : undefined} onClick={() => cambiar('proyectos')} title={enEdicion.nombre}>
      <span className="lat-texto">
        <strong>{enEdicion.nombre}</strong>
        <span className="tenue">{enEdicion.plantilla ? 'Plantilla abierta' : 'Proyecto abierto'}</span>
      </span>
    </button>
  );

  const logo = (
    <h1>
            {/* Se muestra un solo logo según el estilo y la apariencia (el CSS oculta los demás) */}
            <img className="logo logo-claro" src={logoClaro} width={720} height={175} alt="RinoCost: presupuesta, planifica, ahorra" />
            <img className="logo logo-oscuro" src={logoOscuro} width={720} height={168} alt="RinoCost: presupuesta, planifica, ahorra" />
            <img className="logo logo-moderno" src={logoModerno} width={720} height={157} alt="RinoCost: presupuesta, planifica, ahorra" />
          </h1>
  );
  const botonAjustes = (
        <button type="button" className={ajustes ? 'lat-ajustes activo' : 'lat-ajustes'} aria-expanded={ajustes} aria-haspopup="dialog" aria-controls="lat-panel-ajustes"
                title="Apariencia y menú" onClick={() => setAjustes((a) => !a)}>
          <Icono forma="ajustes" /> <span className="lat-texto-btn">Apariencia y menú</span>
        </button>
  );

  // La comunidad (foro, bibliotecas y plantillas de otras personas) es un sitio aparte: no va entre las secciones de trabajo sino separada, junto a la cuenta.
  const botonPortal = (
    <button type="button" className={vista === 'comunidad' ? 'lat-portal activo' : 'lat-portal'} onClick={() => cambiar('comunidad')}
            title="Comunidad: foro, bibliotecas y plantillas de otras personas. Se abre en su propia ventana.">
      <Icono forma="comunidad" />
      <span className="lat-portal-texto"><strong>Comunidad</strong><small>Foro y recursos compartidos</small></span>
      <Icono forma="externo" />
    </button>
  );
  const botonSesion = <MenuCuenta vista={vista} abierto={cuenta} onAbrir={setCuenta} onIr={cambiar} />;
  const botonesInferiores = <>{botonPortal}{botonAjustes}{botonSesion}</>;

  return (
    <>
      <button type="button" className="boton hamburguesa" aria-expanded={abierto} aria-controls="menu-lateral" aria-label={abierto ? 'Cerrar menú' : 'Abrir menú'} onClick={onAlternar}>
        <span className="hb-texto">{abierto ? 'Cerrar menú' : 'Menú'}</span>
      </button>
      {/* Teléfono: atajos siempre a la vista en la barra superior (el CSS los oculta en pantallas grandes) */}
      <nav className="movil-atajos" aria-label="Atajos">
        {ATAJOS_MOVIL.map((a) => (
          <button key={a.id} type="button" title={a.titulo} aria-label={a.titulo}
                  className={(a.id === 'proyectos' ? enListado : vista === a.id) ? 'atajo activo' : 'atajo'}
                  onClick={() => (a.id === 'proyectos' ? inicio() : cambiar(a.id))}>
            <Icono forma={a.icono} />
          </button>
        ))}
      </nav>
      {modo === 'auto' && (
        <button type="button" className="lat-zona" aria-label="Mostrar el menú" title="Mostrar el menú"
                onMouseEnter={mostrar} onMouseLeave={ocultar} onClick={() => { pendiente(); setVisible(true); }} />
      )}
      <aside id="menu-lateral" ref={caja}
             className={['lateral', abierto && 'abierto', expandida && 'expandida', esCinta && 'cinta'].filter(Boolean).join(' ')}
             onFocus={(e) => setFoco(e.target.matches(':focus-visible'))}
             onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFoco(false); }}
             onMouseEnter={() => { if (modo === 'auto') mostrar(); }}
             onMouseLeave={() => { if (modo === 'auto') ocultar(); }}>
        {esCinta ? (
          <BarraCinta pestanas={PESTANAS} activa={pestanaActiva} onPestana={irPestana} logo={logo} ajustes={botonesInferiores}
                      contexto={enEdicion ? `${enEdicion.plantilla ? 'Plantilla' : 'Proyecto'}: ${enEdicion.nombre}` : null} />
        ) : (
          <>
        <div className="marca">{logo}</div>

        <button type="button" className={vista === 'nuevo' ? 'lat-nuevo activo' : 'lat-nuevo'} onClick={() => cambiar('nuevo')} title="Nuevo proyecto" aria-label="Nuevo proyecto">
          <Icono forma="mas" /> <span className="lat-texto-btn">Nuevo proyecto</span>
        </button>

        <nav aria-label="Secciones de la aplicación" className="lat-nav">
          <section className="lat-seccion" aria-label="Proyectos">
            <ul className="menu">
              <li>
                <button type="button" className={enListado ? 'opcion activa' : 'opcion'}
                        aria-current={enListado ? 'page' : undefined} onClick={inicio} title="Proyectos">
                  <Icono forma="carpeta" />
                  <span className="lat-texto">
                    <strong>Proyectos{total > 0 && <span className="lat-cuenta">{total}</span>}</strong>
                    <span className="tenue">Todos tus presupuestos</span>
                  </span>
                </button>
                {enEdicion && !enEdicion.plantilla && filaAbierta}
              </li>
            </ul>
          </section>

          {SECCIONES.map((s) => (
            <section key={s.titulo} className="lat-seccion" aria-label={s.titulo}>
              <div className="lat-cab"><h2>{s.titulo}</h2></div>
              {s.nota && <p className="lat-nota">{s.nota}</p>}
              <ul className="menu">
                {s.opciones.map((o) => (
                  <li key={o.id}>
                    <button type="button" className={vista === o.id ? 'opcion activa' : 'opcion'}
                            aria-current={vista === o.id ? 'page' : undefined} onClick={() => cambiar(o.id)} title={o.titulo}>
                      <Icono forma={o.icono} />
                      <span className="lat-texto"><strong>{o.corto ? <><span className="t-largo">{o.titulo}</span><span className="t-corto">{o.corto}</span></> : o.titulo}</strong><span className="tenue">{o.ayuda}</span></span>
                    </button>
                    {o.id === 'bibliotecas' && enEdicion?.plantilla && filaAbierta}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </nav>

        <div className="lat-pie">{botonesInferiores}</div>
          </>
        )}
      </aside>
      {ajustes && (
        <div ref={panel} id="lat-panel-ajustes" className="lat-panel" role="dialog" aria-label="Apariencia y menú"
             onMouseEnter={() => { if (modo === 'auto') mostrar(); }} onMouseLeave={() => { if (modo === 'auto') ocultar(); }}>
          <div className="lat-disp-grupo">
            <div role="radiogroup" aria-label="Fijar u ocultar el menú">
              <span className="lat-tema-titulo">Fijar u ocultar</span>
              <div className="lat-tema-opciones dos">
                {MODOS.map((m) => (
                  <button key={m.id} type="button" role="radio" aria-checked={modo === m.id} title={m.ayuda}
                          className={modo === m.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirModo(m.id)}>
                    <Icono forma={m.icono} /> {m.texto}
                  </button>
                ))}
              </div>
            </div>
            <div role="radiogroup" aria-label="Tamaño del menú">
              <span className="lat-tema-titulo">Tamaño</span>
              <div className="lat-tema-opciones dos">
                {TAMANOS.map((t) => (
                  <button key={t.id} type="button" role="radio" aria-checked={tamano === t.id} title={t.ayuda}
                          className={tamano === t.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirTamano(t.id)}>
                    <Icono forma={t.icono} /> {t.texto}
                  </button>
                ))}
              </div>
            </div>
            <div role="radiogroup" aria-label="Posición del menú">
              <span className="lat-tema-titulo">Posición</span>
              <div className="lat-tema-opciones dos">
                {POSICIONES.map((p) => (
                  <button key={p.id} type="button" role="radio" aria-checked={posicion === p.id} title={p.ayuda}
                          className={posicion === p.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirPosicion(p.id)}>
                    <Icono forma={p.icono} /> {p.texto}
                  </button>
                ))}
              </div>
            </div>
            {posicion === 'arriba' && (
              <div role="radiogroup" aria-label="Tipo de barra superior">
                <span className="lat-tema-titulo">Barra superior</span>
                <div className="lat-tema-opciones dos">
                  {BARRAS.map((b) => (
                    <button key={b.id} type="button" role="radio" aria-checked={(b.id === 'cinta') === cinta} title={b.ayuda}
                            className={(b.id === 'cinta') === cinta ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirCinta(b.id === 'cinta')}>
                      <Icono forma={b.icono} /> {b.texto}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
          <div className="lat-panel-linea" />
          <div role="radiogroup" aria-label="Apariencia">
            <span className="lat-tema-titulo">Apariencia</span>
            <div className="lat-tema-opciones cuatro">
              {TEMAS.map((t) => (
                <button key={t.id} type="button" role="radio" aria-checked={tema === t.id} title={t.ayuda}
                        className={tema === t.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirTema(t.id)}>
                  <Icono forma={t.icono} /> {t.texto}
                </button>
              ))}
            </div>
          </div>
          <div role="radiogroup" aria-label="Estilo">
            <span className="lat-tema-titulo">Estilo</span>
            <div className="lat-tema-opciones dos">
              {ESTILOS.map((e) => (
                <button key={e.id} type="button" role="radio" aria-checked={estilo === e.id} title={e.ayuda}
                        className={estilo === e.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirEstilo(e.id)}>
                  <span className="lat-muestra" aria-hidden="true">{e.muestra.map((c) => <i key={c} style={{ background: c }} />)}</span> {e.texto}
                </button>
              ))}
            </div>
          </div>
          <div className="lat-panel-linea" />
          <label className="lat-check" title="Barra al pie de la pantalla con los módulos en pestañas y los datos del proyecto">
            <input type="checkbox" checked={barraInf} onChange={(e) => elegirBarraInf(e.target.checked)} />
            <span>Barra inferior del proyecto<small>Módulos en pestañas y datos clave</small></span>
          </label>
        </div>
      )}
    </>
  );
}
