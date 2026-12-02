import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from './api';
import { Bibliotecas } from './components/Bibliotecas';
import { EditorBiblioteca } from './components/EditorBiblioteca';
import { Configuracion } from './components/Configuracion';
import { IndicadorActividad } from './components/IndicadorActividad';
import { MenuLateral, type Vista } from './components/MenuLateral';
import { Modelos } from './components/Modelos';
import { NuevoProyecto } from './components/NuevoProyecto';
import { ProyectoVista } from './components/ProyectoVista';
import type { BibliotecaOut, ModeloCostos, ProyectoNuevo, ProyectoOut, ProyectoResumen } from './types';

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function App() {
  const [lista, setLista] = useState<ProyectoResumen[]>([]);
  const [bibliotecas, setBibliotecas] = useState<BibliotecaOut[]>([]);
  const [actual, setActual] = useState<ProyectoOut | null>(null);
  const [mensaje, setMensaje] = useState<{ texto: string; error: boolean }>({ texto: '', error: false });
  const [bibAbierta, setBibAbierta] = useState<BibliotecaOut | null>(null);
  const [modelos, setModelos] = useState<ModeloCostos[]>([]);
  const [creando, setCreando] = useState(false);
  const [vista, setVista] = useState<Vista>('proyectos');
  const [menuAbierto, setMenuAbierto] = useState(false);

  const recargar = useCallback(async () => {
    const [proyectos, bibs] = await Promise.all([api.listar(), api.bibliotecas()]);
    setLista(proyectos);
    setBibliotecas(bibs);
  }, []);

  const recargarModelos = useCallback(async () => {
    setModelos(await api.modelosCosto());
  }, []);

  useEffect(() => {
    recargarModelos().catch((e) => setMensaje({ texto: mensajeDe(e), error: true }));
    recargar().catch((e) => setMensaje({ texto: mensajeDe(e), error: true }));
  }, [recargar]);

  function cambiarVista(v: Vista) {
    setVista(v);
    setMenuAbierto(false);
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
      await mostrarNuevo(await api.duplicarProyecto(id));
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

  async function importarBiblioteca(archivo: File) {
    try {
      setMensaje({ texto: `Leyendo ${archivo.name}…`, error: false });
      const r = await api.importarBiblioteca(archivo);
      await recargar();
      const problemas = r.alertas.filter((a) => a.nivel !== 'info');
      const detalle = problemas.slice(0, 3).map((a) => (a.fila ? `fila ${a.fila}: ${a.mensaje}` : a.mensaje)).join(' · ');
      setMensaje({
        texto:
          `Biblioteca «${r.biblioteca.nombre}»: ${r.biblioteca.total_apus} APU y ${r.biblioteca.total_lineas} líneas.` +
          (problemas.length ? ` ${problemas.length} avisos: ${detalle}${problemas.length > 3 ? '…' : ''}` : ''),
        error: false,
      });
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function borrarBiblioteca(b: BibliotecaOut) {
    if (!window.confirm(`¿Eliminar la biblioteca “${b.nombre}” y sus ${b.total_apus} APU? Los APU ya copiados a proyectos se conservan.`)) return;
    try {
      await api.borrarBiblioteca(b.id);
      await recargar();
    } catch (e) {
      setMensaje({ texto: mensajeDe(e), error: true });
    }
  }

  async function borrar() {
    if (!actual || !window.confirm(`¿Eliminar el proyecto “${actual.nombre}”? Esta acción no se puede deshacer.`)) return;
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

  return (
    <div className="app">
      <IndicadorActividad />
      <MenuLateral
        vista={vista} onCambiar={cambiarVista} abierto={menuAbierto} onAlternar={() => setMenuAbierto((a) => !a)}
        proyectos={lista} actualId={actual?.id ?? null} onAbrir={(id) => void abrir(id)} onInicio={irAInicio}
      />

      <main className="principal">
        {mensaje.texto && (
          <p className={mensaje.error ? 'mensaje error' : 'mensaje'} role={mensaje.error ? 'alert' : 'status'}>
            {mensaje.texto}
          </p>
        )}
        {vista === 'bibliotecas' && !bibAbierta && (
          <Bibliotecas bibliotecas={bibliotecas} onImportar={(f) => void importarBiblioteca(f)} onBorrar={(b) => void borrarBiblioteca(b)}
            onAbrir={setBibAbierta}
            onPrioridad={(b, n) => { api.edPrioridadBiblioteca(b.id, n).then(() => recargar()).catch((e) => setMensaje({ texto: mensajeDe(e), error: true })); }}
            onCrear={(nombre) => { api.edCrearBiblioteca(nombre).then(async (b) => { await recargar(); setBibAbierta(b); }).catch((e) => setMensaje({ texto: mensajeDe(e), error: true })); }} />
        )}
        {vista === 'bibliotecas' && bibAbierta && (
          <EditorBiblioteca key={bibAbierta.id} biblioteca={bibAbierta} onVolver={() => setBibAbierta(null)} onCambio={() => void recargar()} />
        )}
        {vista === 'modelos' && <Modelos modelos={modelos} onCambio={() => void recargarModelos()} />}
        {vista === 'configuracion' && <Configuracion />}
        {vista === 'nuevo' && (
          <NuevoProyecto modelos={modelos} ocupado={creando} onCrearBlanco={(d) => void crearEnBlanco(d)}
                         onImportarB1={(f, n, m) => void importar(f, n, m)} />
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
              onBorrar={() => void borrar()}
              onDuplicar={() => void duplicar(actual.id)}
            />
          ) : (
            <Inicio proyectos={lista} onAbrir={(id) => void abrir(id)} onNuevo={() => cambiarVista('nuevo')} onDuplicar={(id) => void duplicar(id)} />
          ))}
      </main>
    </div>
  );
}

const fechaCorta = new Intl.DateTimeFormat('es-BO', { day: '2-digit', month: 'short', year: 'numeric' });

/** Pantalla de inicio: todos los proyectos y cómo empezar uno nuevo. */
function Inicio({ proyectos, onAbrir, onNuevo, onDuplicar }: {
  proyectos: ProyectoResumen[]; onAbrir: (id: number) => void; onNuevo: () => void; onDuplicar: (id: number) => void;
}) {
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
          <h2>Mis proyectos</h2>
          <p className="tenue">{proyectos.length} {proyectos.length === 1 ? 'proyecto' : 'proyectos'}</p>
        </div>
        <button type="button" className="boton primario" onClick={onNuevo}>＋ Nuevo proyecto</button>
      </header>
      <div className="tabla-caja">
        <table>
          <thead>
            <tr><th>Proyecto</th><th>Cliente o entidad</th><th className="num">Módulos</th><th className="num">Ítems</th><th className="num">Total (Bs)</th><th>Creado</th><th><span className="sr-only">Acciones</span></th></tr>
          </thead>
          <tbody>
            {proyectos.map((p) => (
              <tr key={p.id}>
                <td><button type="button" className="enlace" onClick={() => onAbrir(p.id)}>{p.nombre}</button>{p.archivo_b1 ? '' : <span className="chip manual">en blanco</span>}</td>
                <td className="tenue">{p.entidad || '—'}</td>
                <td className="num">{p.total_modulos}</td>
                <td className="num">{p.total_items}</td>
                <td className="num">{formato.format(Number(p.total))}</td>
                <td className="tenue">{fechaCorta.format(new Date(p.creado_en))}</td>
                <td><button type="button" className="enlace" aria-label={`Duplicar ${p.nombre}`} onClick={() => onDuplicar(p.id)}>Duplicar</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
