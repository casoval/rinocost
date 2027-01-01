import { useCinta, type IconoCinta } from '../cintaContexto';
import { useRef, useState, type FormEvent } from 'react';
import type { ModeloCostos, PlantillaOut, ProyectoNuevo } from '../types';
import { DocumentosLicitacion, type Seleccion } from './DocumentosLicitacion';
import './nuevo.css';

type Como = 'blanco' | 'b1' | 'virtual' | 'plantilla' | 'licitacion';

interface Props {
  modelos: ModeloCostos[];
  ocupado: boolean;
  onCrearBlanco: (datos: ProyectoNuevo) => void;
  onImportarB1: (archivo: File, nombre: string, modelo: string) => void;
  /** Propuesta virtual (RUPE): Excel del Formulario 100 del SICOES. */
  onImportarVirtual: (archivo: File, nombre: string, modelo: string) => void;
  onImportarLicitacion: (archivos: File[], nombre: string, modelo: string) => void;
  plantillas: PlantillaOut[];
  /** Plantilla ya elegida (viene de Bibliotecas → Plantillas → «Usar en un proyecto nuevo»). */
  plantillaInicial: number | null;
  onAplicarPlantilla: (id: number, datos: ProyectoNuevo) => void;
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
    titulo: 'Propuesta física: importar el B-1',
    ayuda: 'Para propuestas que se presentan impresas: subes el Formulario B-1 (PDF) y se leen los módulos, ítems, unidades y cantidades.',
    pasos: 'Luego importas las especificaciones del pliego y vinculas tus APU.',
  },
  {
    id: 'virtual',
    titulo: 'Propuesta virtual (SICOES / RUPE)',
    ayuda: 'Para propuestas que se presentan por el RUPE: subes el Excel del Formulario 100 (volúmenes de obra) y cada ítem conserva su código del SICOES.',
    pasos: 'Al terminar descargas los formatos que el RUPE importa: B-3 (materiales, mano de obra, equipo) y cantidades.',
  },
  {
    id: 'licitacion',
    titulo: 'Desde el DBC y las especificaciones',
    ayuda: 'Subes el DBC, las especificaciones técnicas o ambos (Word o PDF). Se reconoce qué es cada archivo.',
    pasos: 'Se arman los ítems con sus cantidades y especificaciones, y quedan las recomendaciones como alertas.',
  },
  {
    id: 'plantilla',
    titulo: 'Desde una plantilla',
    ayuda: 'Empiezas con los módulos, ítems, cantidades y análisis de precio de una plantilla tuya (por ejemplo «Casa genérica»).',
    pasos: 'Se copia: lo que cambies en el proyecto no cambia la plantilla.',
  },
];

/** Pantalla para empezar un proyecto: en blanco o desde el Formulario B-1. */
export function NuevoProyecto({ modelos, ocupado, onCrearBlanco, onImportarB1, onImportarVirtual, onImportarLicitacion, plantillas, plantillaInicial, onAplicarPlantilla }: Props) {
  const [como, setComo] = useState<Como>(plantillaInicial != null && plantillas.some((p) => p.id === plantillaInicial) ? 'plantilla' : 'blanco');
  const [plantillaId, setPlantillaId] = useState<string>(plantillaInicial != null ? String(plantillaInicial) : '');
  const [modeloPl, setModeloPl] = useState('');   // vacío = el modelo de cálculo de la plantilla
  const elegida = plantillas.find((p) => String(p.id) === plantillaId);
  const [nombre, setNombre] = useState('');
  const [entidad, setEntidad] = useState('');
  const [ubicacion, setUbicacion] = useState('');
  const [notas, setNotas] = useState('');
  const [modelo, setModelo] = useState('predefinido:bolivia_b2');
  const [virtual, setVirtual] = useState(false);
  const [cuce, setCuce] = useState('');
  const [archivo, setArchivo] = useState<File | null>(null);
  const [seleccion, setSeleccion] = useState<Seleccion>({ archivos: [], separados: false, completa: false });
  const entrada = useRef<HTMLInputElement>(null);

  const puedeEnviar = !ocupado && (como === 'blanco' ? nombre.trim() !== '' : como === 'plantilla' ? nombre.trim() !== '' && !!elegida : como === 'licitacion' ? seleccion.completa : archivo !== null);
  const esArchivo = como === 'b1' || como === 'virtual' || como === 'licitacion';

  function enviar(e?: FormEvent) {
    e?.preventDefault();
    if (!puedeEnviar) return;
    if (como === 'plantilla' && elegida) {
      onAplicarPlantilla(elegida.id, { nombre: nombre.trim(), entidad: entidad.trim(), ubicacion: ubicacion.trim(), notas: notas.trim(), modelo: modeloPl });
    } else if (como === 'blanco') {
      onCrearBlanco({ nombre: nombre.trim(), entidad: entidad.trim(), ubicacion: ubicacion.trim(), notas: notas.trim(), modelo,
        modalidad: virtual ? 'virtual' : 'fisica', cuce: virtual ? cuce.trim() : '' });
    } else if (como === 'licitacion') {
      onImportarLicitacion(seleccion.archivos, nombre, modelo);
    } else if (archivo && como === 'virtual') {
      onImportarVirtual(archivo, nombre, modelo);
    } else if (archivo) {
      onImportarB1(archivo, nombre, modelo);
    }
  }

  const COMO: Record<Como, { texto: string; icono: IconoCinta }> = {
    blanco: { texto: 'En blanco', icono: 'documento' },
    b1: { texto: 'Importar B-1', icono: 'subir' },
    virtual: { texto: 'Propuesta virtual', icono: 'subir' },
    licitacion: { texto: 'DBC y especificaciones', icono: 'subir' },
    plantilla: { texto: 'Desde plantilla', icono: 'plantilla' },
  };
  useCinta('nuevo', 1, [
    { titulo: 'Empezar', comandos: OPCIONES.map((o) => ({ id: o.id, titulo: COMO[o.id].texto, icono: COMO[o.id].icono, activo: como === o.id, ayuda: o.titulo, onClick: () => setComo(o.id) })) },
    { titulo: 'Proyecto', comandos: [{ id: 'crear', titulo: esArchivo ? 'Importar y crear' : 'Crear proyecto', icono: 'check', destacado: true, deshabilitado: !puedeEnviar, ayuda: 'Crear el proyecto con lo que llenaste', onClick: () => enviar() }] },
  ]);

  return (
    <section className="nuevo">
      <header className="cabecera">
        <div>
          <h2>Nuevo proyecto</h2>
          <p className="tenue">Elige cómo quieres empezar. Después puedes cambiar el nombre y los datos cuando quieras.</p>
        </div>
      </header>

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
        {como === 'plantilla' && (
          <label className="nuevo-campo">
            <span>Plantilla *</span>
            {plantillas.length === 0 ? (
              <span className="tenue">Todavía no tienes plantillas. Créalas en Bibliotecas → Plantillas, o guarda uno de tus proyectos como plantilla.</span>
            ) : (
              <>
                <select aria-label="Plantilla a usar" value={plantillaId} onChange={(e) => setPlantillaId(e.target.value)} required>
                  <option value="">Elige una plantilla…</option>
                  {plantillas.map((p) => <option key={p.id} value={p.id}>{p.nombre} · {p.total_items} {p.total_items === 1 ? 'ítem' : 'ítems'}</option>)}
                </select>
                {elegida && (
                  <span className="tenue">
                    {elegida.descripcion ? `${elegida.descripcion} — ` : ''}{elegida.total_modulos} módulo(s), {elegida.total_items} ítem(s)
                    {elegida.modulos.length > 0 ? `: ${elegida.modulos.join(', ')}${elegida.total_modulos > elegida.modulos.length ? '…' : ''}` : ''}.
                  </span>
                )}
              </>
            )}
          </label>
        )}
        <label className="nuevo-campo">
          <span>Nombre del proyecto{esArchivo ? ' (opcional: si lo dejas vacío se usa el del archivo)' : ' *'}</span>
          <input className="campo" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={200}
                 placeholder="Ej.: Construcción de vivienda familiar" autoFocus required={como === 'blanco'} />
        </label>

        {como === 'blanco' && (
          <div className="nuevo-fila">
            <label className="nuevo-campo">
              <span>Modalidad de la propuesta</span>
              <select value={virtual ? 'virtual' : 'fisica'} onChange={(e) => setVirtual(e.target.value === 'virtual')}>
                <option value="fisica">Física (impresa)</option>
                <option value="virtual">Virtual (SICOES / RUPE)</option>
              </select>
            </label>
            {virtual && (
              <label className="nuevo-campo">
                <span>CUCE</span>
                <input className="campo" value={cuce} onChange={(e) => setCuce(e.target.value)} maxLength={40} />
              </label>
            )}
          </div>
        )}

        {!esArchivo && (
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

        {como === 'licitacion' && <DocumentosLicitacion onCambio={setSeleccion} />}

        {esArchivo && como !== 'licitacion' && (
          <div className="nuevo-campo">
            <span>{como === 'virtual' ? 'Formulario 100 del SICOES (Excel .xlsx) *' : 'Formulario B-1 (PDF) *'}</span>
            {como === 'virtual' && <span className="tenue">En sicoes.gob.bo → Contrataciones → Convocatorias, columna «Formularios» → FORM 100. El CUCE y el objeto se leen del archivo.</span>}
            <div className="acciones">
              <button type="button" className="boton" onClick={() => entrada.current?.click()}>
                {archivo ? 'Cambiar archivo' : 'Elegir archivo…'}
              </button>
              <span className="tenue">{archivo ? archivo.name : 'Ningún archivo elegido'}</span>
            </div>
            <input ref={entrada} type="file" accept={como === 'virtual' ? '.xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'application/pdf,.pdf'} hidden
                   onChange={(e) => { setArchivo(e.target.files?.[0] ?? null); e.target.value = ''; }} />
          </div>
        )}

        <label className="nuevo-campo">
          <span>Modelo de cálculo del precio</span>
          <select value={como === 'plantilla' ? modeloPl : modelo} onChange={(e) => (como === 'plantilla' ? setModeloPl(e.target.value) : setModelo(e.target.value))}>
            {como === 'plantilla' && <option value="">El de la plantilla</option>}
            {modelos.map((m) => (
              <option key={m.clave} value={m.clave}>{m.propio ? `★ ${m.nombre}` : m.nombre}</option>
            ))}
          </select>
          <span className="tenue">Cómo se pasa del costo directo al precio unitario. Se puede cambiar después, dentro del proyecto.</span>
        </label>

        <div className="acciones">
          <button type="submit" className="boton primario" disabled={!puedeEnviar}>
            {ocupado ? 'Creando…' : como === 'blanco' ? 'Crear proyecto' : como === 'plantilla' ? 'Crear proyecto desde la plantilla' : como === 'virtual' ? 'Leer el Formulario 100 y crear el proyecto' : como === 'licitacion' ? 'Leer los documentos y crear el proyecto' : 'Leer el B-1 y crear el proyecto'}
          </button>
        </div>
      </form>
    </section>
  );
}
