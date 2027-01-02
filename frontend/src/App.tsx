import type { Destino } from './components/EditorBiblioteca';
import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { type CambioItem, type CambioLineas, api, mensajeDe } from './api';
import { aplicarCambioItem } from './cambioItem';
import { mostrarInformeDeImportacion } from './informeImportacion';
import { importeEn, useVistaMoneda } from './moneda';
import { useMonedas } from './monedaContexto';
import { Bibliotecas } from './components/Bibliotecas';
import { MenuLateral, type Vista } from './components/MenuLateral';
import { NuevoProyecto } from './components/NuevoProyecto';
import { gruposCintaArchivo } from './archivo';
import { ComunidadShell } from './components/ComunidadShell';
import { BotonPublicar } from './components/BotonPublicar';
import { ProveedorPublicaciones } from './publicaciones';
import { enlaces, esRutaComunidad, leerRuta, tomarDestino, useRuta } from './ruta';
import { alFallarCarga } from './recargaTrasDespliegue';
import { useSesion } from './sesion';
import type { BibliotecaOut, ModeloCostos, PlantillaOut, ProyectoNuevo, ProyectoOut, ProyectoResumen } from './types';
import { Plantillas } from './components/Plantillas';
import { useCinta, type GrupoCinta } from './cintaContexto';
import BarraArchivo from './components/BarraArchivo';
import { avisar, cerrarAvisoDe, confirmar, pedirTexto } from './avisos';

// Pantallas que no se necesitan al entrar: cada una se descarga la primera vez que se abre (el archivo principal pesa mucho menos).
const EditorBiblioteca = lazy(() => import('./components/EditorBiblioteca').then((m) => ({ default: m.EditorBiblioteca })).catch(alFallarCarga));
const Configuracion = lazy(() => import('./components/Configuracion').then((m) => ({ default: m.Configuracion })).catch(alFallarCarga));
const DisenoFormularios = lazy(() => import('./components/DisenoFormularios').then((m) => ({ default: m.DisenoFormularios })).catch(alFallarCarga));
const Modelos = lazy(() => import('./components/Modelos').then((m) => ({ default: m.Modelos })).catch(alFallarCarga));
const ProyectoVista = lazy(() => import('./components/ProyectoVista').then((m) => ({ default: m.ProyectoVista })).catch(alFallarCarga));
const Administracion = lazy(() => import('./components/Administracion').then((m) => ({ default: m.Administracion })).catch(alFallarCarga));
const MiPlan = lazy(() => import('./components/MiPlan').then((m) => ({ default: m.MiPlan })).catch(alFallarCarga));
const Asistente = lazy(() => import('./components/Asistente').then((m) => ({ default: m.Asistente })).catch(alFallarCarga));
const VentanaAsistente = lazy(() => import('./components/VentanaAsistente').then((m) => ({ default: m.VentanaAsistente })).catch(alFallarCarga));
const Catalogos = lazy(() => import('./components/Catalogos').then((m) => ({ default: m.Catalogos })).catch(alFallarCarga));
const PanelMonedas = lazy(() => import('./components/PanelMonedas').then((m) => ({ default: m.PanelMonedas })).catch(alFallarCarga));


export default function App() {
  const { usuario } = useSesion();
  useVistaMoneda(); // si la persona cambia de moneda (o llegan sus preferencias), toda la app se vuelve a dibujar
  const [lista, setLista] = useState<ProyectoResumen[]>([]);
  const [bibliotecas, setBibliotecas] = useState<BibliotecaOut[]>([]);
  const [actual, setActual] = useState<ProyectoOut | null>(null);
  const [mensaje, setMensaje] = useState<{ texto: string; error: boolean }>({ texto: '', error: false });
  const [bibAbierta, setBibAbierta] = useState<BibliotecaOut | null>(null);
  const [destinoBib, setDestinoBib] = useState<Destino | null>(null);
  const [plantillas, setPlantillas] = useState<PlantillaOut[]>([]);
  const [bibTab, setBibTab] = useState<'bibliotecas' | 'plantillas'>('bibliotecas');
  const [plantillaElegida, setPlantillaElegida] = useState<number | null>(null);
  const [modelos, setModelos] = useState<ModeloCostos[]>([]);
  const [creando, setCreando] = useState(false);
  const [vista, setVista] = useState<Vista>('proyectos');
  const [menuAbierto, setMenuAbierto] = useState(false);

  const recargar = useCallback(async () => {
    const [proyectos, bibs, plant] = await Promise.all([api.listar(), api.bibliotecas(), api.plantillas()]);
    setLista(proyectos);
    setBibliotecas(bibs);
    setPlantillas(plant);
  }, []);

  const recargarModelos = useCallback(async () => {
    setModelos(await api.modelosCosto());
  }, []);

  // Los mensajes de la pantalla («Plantilla guardada…», errores…) salen como aviso flotante: se ven sin importar cuánto se haya bajado
  // en la página, y también en pantalla grande. Con «…» al final es un trabajo en curso: se queda hasta que llegue el resultado.
  useEffect(() => {
    if (!mensaje.texto) { cerrarAvisoDe('app'); return; }
    if (mensaje.error) avisar('error', mensaje.texto, { clave: 'app' });
    else if (mensaje.texto.endsWith('…')) avisar('info', mensaje.texto, { clave: 'app', duracion: 0 });
    else avisar('ok', mensaje.texto, { clave: 'app' });
  }, [mensaje]);

  useEffect(() => {
    recargarModelos().catch((e) => setMensaje({ texto: mensajeDe(e), error: true }));
    recargar().catch((e) => setMensaje({ texto: mensajeDe(e), error: true }));
  }, [recargar]);

  // La comunidad se navega con «#»: un enlace compartido (#/p/12) abre la app en esa publicación, y al entrar se vuelve a donde se estaba.
  const ruta = useRuta();
  useEffect(() => {
    const destino = tomarDestino();
    if (destino) window.location.hash = destino;
  }, []);
  useEffect(() => { if (esRutaComunidad(ruta)) setMenuAbierto(false); }, [ruta]);
  // Con el cajón del menú abierto (teléfono), «Esc» lo cierra
  useEffect(() => {
    if (!menuAbierto) return;
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuAbierto(false); };
    document.addEventListener('keydown', tecla);
    return () => document.removeEventListener('keydown', tecla);
  }, [menuAbierto]);

  function cambiarVista(v: Vista) {
    setMenuAbierto(false);
    // La comunidad es una ventana aparte (con su propia cabecera): no es una vista más de la app. Se abre por su dirección «#/comunidad».
    if (v === 'comunidad') { if (!esRutaComunidad(leerRuta())) window.location.hash = enlaces.comunidad; return; }
    setVista(v);
  }

  /** Desde una publicación recién llevada: abre la biblioteca o muestra las plantillas. */
  async function abrirLlevado(tipo: 'biblioteca' | 'plantilla', id: number) {
    try {
      const [proyectos, bibs, plant] = await Promise.all([api.listar(), api.bibliotecas(), api.plantillas()]);
      setLista(proyectos); setBibliotecas(bibs); setPlantillas(plant);
      setActual(null);
      if (tipo === 'biblioteca') { setBibTab('bibliotecas'); setBibAbierta(bibs.find((b) => b.id === id) ?? null); } else { setBibAbierta(null); setBibTab('plantillas'); }
      setVista('bibliotecas');
      window.location.hash = enlaces.inicio;   // sale de la comunidad y vuelve a la app, ya en lo recién llevado
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function abrir(id: number) {
    try {
      setVista('proyectos');
      setMenuAbierto(false);
      setMensaje({ texto: '', error: false });
      setActual(await api.obtener(id));
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  function irAInicio() {
    setActual(null);
    setVista('proyectos');
    setMenuAbierto(false);
  }

  /** Muestra el proyecto recién creado: lo abre en la vista de proyectos y actualiza la lista del menú. */
  async function mostrarNuevo(nuevo: ProyectoOut) {
    setActual(nuevo);
    setVista('proyectos');
    setMenuAbierto(false);
    setMensaje({ texto: '', error: false });
    await recargar();
  }

  async function duplicar(id: number) {
    try {
      setMensaje({ texto: '', error: false });
      const copia = await api.duplicarProyecto(id);
      // La copia no lleva los modelos BIM ni sus vínculos: se avisa (si la consulta falla, no se impide haber duplicado).
      const bim = await api.avisoCopiaBim(id, 'duplicado').catch(() => ({ aviso: null }));
      await mostrarNuevo(copia);
      if (bim.aviso) setMensaje({ texto: `Proyecto duplicado. ${bim.aviso}`, error: false });
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function importar(archivo: File, nombre: string, modelo: string) {
    try {
      setCreando(true);
      setMensaje({ texto: `Leyendo ${archivo.name}…`, error: false });
      await mostrarNuevo(await api.importarB1(archivo, modelo, nombre));
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    } finally {
      setCreando(false);
    }
  }

  async function importarVirtual(archivo: File, nombre: string, modelo: string) {
    try {
      setCreando(true);
      setMensaje({ texto: `Leyendo ${archivo.name}…`, error: false });
      await mostrarNuevo(await api.importarForm100(archivo, modelo, nombre));
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    } finally {
      setCreando(false);
    }
  }

  async function importarLicitacion(archivos: File[], nombre: string, modelo: string) {
    try {
      setCreando(true);
      setMensaje({ texto: 'Leyendo los documentos…', error: false });
      await mostrarNuevo(await api.importarLicitacion(archivos, modelo, nombre));
      setMensaje({ texto: 'Presupuesto armado. Revisa las alertas del proyecto: ahí están las recomendaciones.', error: false });
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    } finally {
      setCreando(false);
    }
  }

  async function crearEnBlanco(datos: ProyectoNuevo) {
    try {
      setCreando(true);
      setMensaje({ texto: '', error: false });
      await mostrarNuevo(await api.crearProyecto(datos));
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    } finally {
      setCreando(false);
    }
  }

  /** Crea un proyecto nuevo con todo lo de la plantilla (copia independiente). */
  async function aplicarPlantilla(id: number, datos: ProyectoNuevo) {
    try {
      setCreando(true);
      setMensaje({ texto: '', error: false });
      await mostrarNuevo(await api.aplicarPlantilla(id, datos));
      setPlantillaElegida(null);
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    } finally {
      setCreando(false);
    }
  }

  /** Guarda una copia del proyecto abierto como plantilla (el proyecto no cambia). */
  async function guardarComoPlantilla() {
    if (!actual) return;
    const nombre = await pedirTexto({ titulo: 'Guardar como plantilla', etiqueta: 'Nombre de la plantilla', ejemplo: 'p. ej. Casa genérica de 2 plantas', valor: actual.nombre, aceptar: 'Guardar' });
    if (!nombre) return;
    try {
      const t = await api.plantillaDesdeProyecto(actual.id, nombre);
      await recargar();
      setMensaje({ texto: `Plantilla «${t.nombre}» guardada con ${t.total_items} ítem(s). La encuentras en Bibliotecas → Plantillas.`, error: false });
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  function volverAPlantillas() {
    setActual(null);
    setBibAbierta(null);
    setBibTab('plantillas');
    cambiarVista('bibliotecas');
    void recargar();
  }

  async function importarBiblioteca(archivo: File, fecha?: string) {
    try {
      setMensaje({ texto: `Leyendo ${archivo.name}…`, error: false });
      const r = await api.importarBiblioteca(archivo, fecha);
      await recargar();
      const problemas = r.alertas.filter((a) => a.nivel !== 'info');
      setMensaje({
        texto:
          `Biblioteca «${r.biblioteca.nombre}»: ${r.biblioteca.total_apus} APU y ${r.biblioteca.total_lineas} líneas.` +
          (problemas.length ? ` ${problemas.length} avisos: se abre la lista completa.` : ''),
        error: false,
      });
      if (r.alertas.length) void mostrarInformeDeImportacion(r.biblioteca.nombre, r.alertas);   // todo el detalle, sin recortar
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function borrarBiblioteca(b: BibliotecaOut) {
    if (!(await confirmar({ titulo: 'Eliminar la biblioteca', mensaje: `¿Eliminar la biblioteca “${b.nombre}” y sus ${b.total_apus} APU? Los APU ya copiados a proyectos se conservan.`, peligro: true, aceptar: 'Eliminar' }))) return;
    try {
      await api.borrarBiblioteca(b.id);
      await recargar();
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function borrar() {
    if (!actual || !(await confirmar({ titulo: 'Eliminar el proyecto', mensaje: `¿Eliminar el proyecto “${actual.nombre}”? Esta acción no se puede deshacer.`, peligro: true, aceptar: 'Eliminar' }))) return;
    try {
      await api.borrar(actual.id);
      setActual(null);
      await recargar();
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  function proyectoActualizado(p: ProyectoOut) {
    setActual(p);
    recargar().catch(() => undefined);
  }

  function itemCambiado(c: CambioItem | CambioLineas | ProyectoOut) {
    setActual((p) => (p ? aplicarCambioItem(p, c) : p));  // sobre el estado más reciente: dos ediciones seguidas no se pisan
  }
  // El total de la lista de proyectos sigue al del proyecto abierto, sin volver a pedir las listas.
  useEffect(() => {
    if (actual) setLista((l) => l.map((x) => (x.id === actual.id && x.total !== actual.total ? { ...x, total: actual.total } : x)));
  }, [actual]);

  // Acciones de la cinta que dependen de la pantalla en que se está (las propias de cada pantalla las registra ella misma)
  const gruposApp: GrupoCinta[] = [];
  // «Nuevo proyecto» ya está siempre en la barra superior: no se repite en la cinta
  if (vista === 'proyectos' && !actual) {
    // la lista de proyectos no necesita grupo propio: Archivo (Abrir, Importar PRESCOM) ya está en la cinta
  } else if (vista === 'proyectos' && actual && !actual.es_plantilla) {
    gruposApp.push({ titulo: 'Ir a', comandos: [
      { id: 'todos', titulo: 'Todos los proyectos', icono: 'carpeta', ayuda: 'Volver a la lista de proyectos', onClick: irAInicio },
    ] });
  } else if (vista === 'bibliotecas' && bibAbierta) {
    gruposApp.push({ titulo: 'Biblioteca', comandos: [{ id: 'volver', titulo: 'Volver a Bibliotecas', icono: 'volver', onClick: () => setBibAbierta(null) }] });
  } else if (vista === 'bibliotecas') {
    gruposApp.push({ titulo: 'Ver', comandos: [
      { id: 'bibliotecas', titulo: 'Bibliotecas', icono: 'libro', activo: bibTab === 'bibliotecas', onClick: () => setBibTab('bibliotecas') },
      { id: 'plantillas', titulo: 'Plantillas', icono: 'plantilla', activo: bibTab === 'plantillas', onClick: () => setBibTab('plantillas') },
    ] });
  }
  useCinta('app', 0, gruposApp);
  // Archivo (Abrir, Guardar, Guardar como, Importar/Exportar PRESCOM): lo mismo que el menú «Archivo» de la página, que se oculta con la cinta
  const hayProyectoAbierto = vista === 'proyectos' && !!actual && !actual.es_plantilla;
  useCinta('archivo', -1, gruposCintaArchivo(hayProyectoAbierto));

  if (esRutaComunidad(ruta)) {
    return (
      <ProveedorPublicaciones>
        <ComunidadShell onIrA={(t, id) => void abrirLlevado(t, id)} onVolver={() => { window.location.hash = enlaces.inicio; }} />
      </ProveedorPublicaciones>
    );
  }

  return (
    <ProveedorPublicaciones>
    <div className="app">
      {menuAbierto && <div className="menu-fondo" onClick={() => setMenuAbierto(false)} aria-hidden="true" />}
      <MenuLateral
        vista={vista} onCambiar={cambiarVista} abierto={menuAbierto} onAlternar={() => setMenuAbierto((a) => !a)}
        total={lista.length} enEdicion={actual ? { nombre: actual.nombre, plantilla: !!actual.es_plantilla } : null} onInicio={irAInicio}
      />

      <main className="principal">
        <Suspense fallback={<p className="tenue" role="status" style={{ padding: '1rem' }}>Cargando…</p>}>
        <BarraArchivo proyecto={hayProyectoAbierto ? actual : null}
          onAbierto={(id) => { void abrir(id).then(recargar); }} onMensaje={(texto, error) => setMensaje({ texto, error })} />
        {vista === 'bibliotecas' && !bibAbierta && (
          <div className="pestanas-bib" role="tablist" aria-label="Bibliotecas y plantillas">
            <button type="button" role="tab" className="pestana-bib" aria-selected={bibTab === 'bibliotecas'} onClick={() => setBibTab('bibliotecas')}>
              Bibliotecas<span className="cuenta">{bibliotecas.length}</span>
            </button>
            <button type="button" role="tab" className="pestana-bib" aria-selected={bibTab === 'plantillas'} onClick={() => setBibTab('plantillas')}>
              Plantillas<span className="cuenta">{plantillas.length}</span>
            </button>
          </div>
        )}
        {vista === 'bibliotecas' && !bibAbierta && bibTab === 'plantillas' && (
          <Plantillas plantillas={plantillas} proyectos={lista} onCambio={() => void recargar()} onEditar={(id) => void abrir(id)}
            onUsar={(id) => { setPlantillaElegida(id); cambiarVista('nuevo'); }}
            onMensaje={(texto, error = false) => setMensaje({ texto, error })} />
        )}
        {vista === 'bibliotecas' && !bibAbierta && bibTab === 'bibliotecas' && (
          <Bibliotecas bibliotecas={bibliotecas} onMensaje={(texto, error = false) => setMensaje({ texto, error })} onImportar={(f, fecha) => void importarBiblioteca(f, fecha)} onBorrar={(b) => void borrarBiblioteca(b)}
            onAbrir={setBibAbierta}
            onOrden={(ids) => { api.ordenarBibliotecas(ids).then(() => recargar()).catch((e) => setMensaje({ texto: mensajeDe(e), error: true })); }}
            onCrear={(nombre) => { api.edCrearBiblioteca(nombre).then(async (b) => { await recargar(); setBibAbierta(b); }).catch((e) => setMensaje({ texto: mensajeDe(e), error: true })); }} />
        )}
        {/* La biblioteca abierta se queda montada (oculta) al cambiar de vista: así, al volver no se recargan sus ítems. */}
        {bibAbierta && (
          <div hidden={vista !== 'bibliotecas'}>
            <EditorBiblioteca key={bibAbierta.id} biblioteca={bibAbierta} bibliotecas={bibliotecas} modelos={modelos} onVolver={() => setBibAbierta(null)}
              activo={vista === 'bibliotecas'}
              destino={destinoBib} onDestinoUsado={() => setDestinoBib(null)}
              onIrBiblioteca={(id, d) => { const b = bibliotecas.find((x) => x.id === id); if (b) { setDestinoBib(d); setBibAbierta(b); window.scrollTo(0, 0); } }}
              onCambio={() => void api.bibliotecas().then(setBibliotecas).catch((e) => setMensaje({ texto: mensajeDe(e), error: true }))} />
          </div>
        )}
        {vista === 'modelos' && <Modelos modelos={modelos} onCambio={() => void recargarModelos()} />}
        {vista === 'diseno' && <DisenoFormularios proyectos={lista} onIrAConfiguracion={() => cambiarVista('configuracion')} />}
        {vista === 'configuracion' && <Configuracion onIrADiseno={() => cambiarVista('diseno')} />}
        {vista === 'catalogos' && <Catalogos bibliotecas={bibliotecas} />}
        {vista === 'monedas' && <PanelMonedas />}
        {vista === 'plan' && <MiPlan />}
        {vista === 'asistente' && <Asistente proyectos={lista} />}
        {vista !== 'asistente' && (
          <VentanaAsistente proyectos={lista} proyectoActual={vista === 'proyectos' && actual && !actual.es_plantilla ? actual.id : null}
            onCambio={(id) => { void api.obtener(id).then((p) => { if (actual?.id === id) proyectoActualizado(p); }).catch((e) => setMensaje({ texto: mensajeDe(e), error: true })); }} />
        )}
        {vista === 'admin' && usuario.rol === 'admin' && <Administracion />}
        {vista === 'nuevo' && (
          <NuevoProyecto modelos={modelos} ocupado={creando} onCrearBlanco={(d) => void crearEnBlanco(d)}
                         onImportarB1={(f, n, m) => void importar(f, n, m)}
                         onImportarVirtual={(f, n, m) => void importarVirtual(f, n, m)}
                         onImportarLicitacion={(f, n, m) => void importarLicitacion(f, n, m)}
                         plantillas={plantillas} plantillaInicial={plantillaElegida} onAplicarPlantilla={(id, d) => void aplicarPlantilla(id, d)} />
        )}
        {vista === 'proyectos' &&
          (actual ? (
            <ProyectoVista
              key={actual.id}
              proyecto={actual}
              modelos={modelos}
              onModelosCambiaron={() => void recargarModelos()}
              bibliotecas={bibliotecas}
              onActualizar={proyectoActualizado}
              onCambioItem={itemCambiado}
              onBorrar={() => void borrar()}
              onDuplicar={() => void duplicar(actual.id)}
              onGuardarPlantilla={() => void guardarComoPlantilla()}
              onVolverPlantillas={volverAPlantillas}
            />
          ) : (
            <Inicio onMensaje={(texto, error = false) => setMensaje({ texto, error })} proyectos={lista} onAbrir={(id) => void abrir(id)} onNuevo={() => cambiarVista('nuevo')} onDuplicar={(id) => void duplicar(id)} />
          ))}
        </Suspense>
      </main>
    </div>
    </ProveedorPublicaciones>
  );
}

const fechaCorta = new Intl.DateTimeFormat('es-BO', { day: '2-digit', month: 'short', year: 'numeric' });

/** Pantalla de inicio: todos los proyectos y cómo empezar uno nuevo. */
function Inicio({ proyectos, onAbrir, onNuevo, onDuplicar, onMensaje }: {
  onMensaje: (texto: string, error?: boolean) => void; proyectos: ProyectoResumen[]; onAbrir: (id: number) => void; onNuevo: () => void; onDuplicar: (id: number) => void;
}) {
  const { defs } = useMonedas();
  const [busqueda, setBusqueda] = useState('');
  const q = busqueda.trim().toLowerCase();
  const visibles = q ? proyectos.filter((p) => `${p.nombre} ${p.entidad ?? ''}`.toLowerCase().includes(q)) : proyectos;
  if (proyectos.length === 0) {
    return (
      <div className="vacio">
        <h2>Empieza tu primer proyecto</h2>
        <p className="tenue">Puedes armarlo desde cero o partir de la convocatoria de una licitación.</p>
        <ol>
          <li><strong>En blanco:</strong> pones el nombre, creas módulos e ítems propios o traídos de tus bibliotecas.</li>
          <li><strong>Con el B-1:</strong> importas el Formulario B-1 (PDF) y los módulos, ítems y cantidades se leen solos.</li>
          <li>Vinculas tus APU, completas los precios y descargas el Excel.</li>
        </ol>
        <p><button type="button" className="boton primario" onClick={onNuevo}>＋ Nuevo proyecto</button></p>
      </div>
    );
  }
  return (
    <section>
      <header className="cabecera">
        <div>
          <h2>Proyectos</h2>
          <p className="tenue">
            {q ? `${visibles.length} de ${proyectos.length}` : proyectos.length} {proyectos.length === 1 ? 'proyecto' : 'proyectos'}
          </p>
        </div>
        <div className="cabecera-der">
          {proyectos.length > 5 && (
            <input type="search" className="buscar-proyectos" value={busqueda} onChange={(e) => setBusqueda(e.target.value)}
                   placeholder="Buscar por nombre o entidad" aria-label="Buscar proyectos" />
          )}
          <button type="button" className="boton primario" onClick={onNuevo}>＋ Nuevo proyecto</button>
        </div>
      </header>
      <div className="tabla-caja">
        <table className="tabla-lista">
          <thead>
            <tr><th>Proyecto</th><th>Cliente o entidad</th><th className="num">Módulos</th><th className="num">Ítems</th><th className="num">Total</th><th>Creado</th><th><span className="sr-only">Acciones</span></th></tr>
          </thead>
          <tbody>
            {visibles.map((p) => (
              <tr key={p.id}>
                <td><button type="button" className="enlace" onClick={() => onAbrir(p.id)}>{p.nombre}</button>{p.archivo_b1 ? '' : <span className="chip manual">en blanco</span>}</td>
                <td className="tenue">{p.entidad || '—'}</td>
                <td className="num">{p.total_modulos}</td>
                <td className="num">{p.total_items}</td>
                <td className="num" title={p.moneda && p.moneda !== 'BOB' ? `Presupuesto en ${p.moneda} al cambio guardado en el proyecto` : undefined}>{importeEn(p.total, p.moneda, p.tc_valor, defs)}</td>
                <td className="tenue">{fechaCorta.format(new Date(p.creado_en))}</td>
                <td><button type="button" className="enlace" aria-label={`Duplicar ${p.nombre}`} onClick={() => onDuplicar(p.id)}>Duplicar</button>{' '}<BotonPublicar tipo="proyecto" objetoId={p.id} tituloInicial={p.nombre} onMensaje={onMensaje} chico /></td>
              </tr>
            ))}
            {visibles.length === 0 && <tr><td colSpan={7} className="tenue">Ningún proyecto coincide con «{busqueda}».</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}
