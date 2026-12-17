import { useRef, useState } from 'react';
import { CampoFecha } from './CampoFecha';
import { useCinta } from '../cintaContexto';
import { URL_PLANTILLA, urlExportarBiblioteca } from '../api';
import { hoy } from '../fechas';
import type { BibliotecaOut } from '../types';
import { Confirmaciones } from './Confirmaciones';
import { EquivalenciasRecursos } from './EquivalenciasRecursos';
import { BotonPublicar } from './BotonPublicar';
import './bibliotecas.css';

interface Props {
  bibliotecas: BibliotecaOut[];
  onImportar: (archivo: File, fecha?: string) => void;
  onBorrar: (b: BibliotecaOut) => void;
  onMensaje?: (texto: string, error?: boolean) => void;
  onCrear: (nombre: string) => void;
  onAbrir: (b: BibliotecaOut) => void;
  /** Nuevo orden de consulta (ids de la primera a la última). */
  onOrden: (ids: number[]) => void;
}

const n = (v: number) => v.toLocaleString('es-BO');
const plural = (v: number, uno: string, varios: string) => `${n(v)} ${v === 1 ? uno : varios}`;

function Dato({ clase, valor, etiqueta }: { clase: string; valor: number; etiqueta: string }) {
  return (
    <li className={`dato ${clase}`} title={`${n(valor)} ${etiqueta.toLowerCase()}`}>
      <strong>{n(valor)}</strong>
      <span>{etiqueta}</span>
    </li>
  );
}

export function Bibliotecas({ bibliotecas, onImportar, onBorrar, onMensaje, onCrear, onAbrir, onOrden }: Props) {
  const entrada = useRef<HTMLInputElement>(null);
  const [fecha, setFecha] = useState(hoy);
  const [nombre, setNombre] = useState('');
  const campoNombre = useRef<HTMLInputElement>(null);
  const ids = bibliotecas.map((b) => b.id);

  const mover = (i: number, delta: -1 | 1) => {
    const nuevo = [...ids];
    [nuevo[i], nuevo[i + delta]] = [nuevo[i + delta], nuevo[i]];
    onOrden(nuevo);
  };

  useCinta('bibliotecas', 1, [
    { titulo: 'Agregar', comandos: [
      { id: 'nueva', titulo: 'Nueva biblioteca', icono: 'carpetaMas', destacado: true, ayuda: 'Crear una biblioteca vacía: escribe su nombre',
        onClick: () => { campoNombre.current?.scrollIntoView({ block: 'center', behavior: 'smooth' }); campoNombre.current?.focus(); } },
      { id: 'importar', titulo: 'Importar Excel', icono: 'subir', ayuda: 'Traer una biblioteca completa desde un archivo Excel', onClick: () => entrada.current?.click() },
      { id: 'modelo', titulo: 'Plantilla de Excel', icono: 'tabla', ayuda: 'Descargar el Excel de ejemplo para importar', onClick: () => window.location.assign(URL_PLANTILLA) },
    ] },
  ]);

  return (
    <section aria-labelledby="t-bib" className="pantalla-bib">
      <header className="cab-pantalla">
        <h2 id="t-bib">Mis bibliotecas</h2>
        <p className="tenue">
          Una biblioteca es un conjunto de <strong>ítems</strong> (con sus materiales, mano de obra y equipo). Al usar un ítem en un proyecto
          se <strong>copia</strong>: editarlo allí no cambia la biblioteca.
        </p>
      </header>

      <div className="panel panel-agregar">
        <h3>Agregar una biblioteca</h3>
        <div className="agregar-rejilla">
          <form className="agregar-opcion" onSubmit={(e) => { e.preventDefault(); if (nombre.trim()) { onCrear(nombre.trim()); setNombre(''); } }}>
            <strong>Crear una vacía</strong>
            <span className="tenue">Empiezas desde cero y agregas tus propios ítems y recursos.</span>
            <div className="acciones">
              <input ref={campoNombre} className="campo" aria-label="Nombre de la biblioteca nueva" placeholder="Nombre, p. ej. «Obras de Cochabamba»" value={nombre} onChange={(e) => setNombre(e.target.value)} />
              <button type="submit" className="boton primario" disabled={!nombre.trim()}>Crear</button>
            </div>
          </form>
          <div className="agregar-opcion">
            <strong>Importar desde Excel</strong>
            <span className="tenue">Trae una biblioteca completa de otra base o de otro programa. Se crea como una biblioteca nueva.</span>
            <label className="tenue">
              Fecha para precios sin cotización{' '}
              <CampoFecha className="campo" etiqueta="Fecha para precios sin cotización" valor={fecha} alCambiar={setFecha} />
            </label>
            <div className="acciones">
              <button type="button" className="boton primario" onClick={() => entrada.current?.click()}>Elegir archivo Excel…</button>
              <a className="enlace-simple" href={URL_PLANTILLA}>Descargar plantilla</a>
            </div>
          </div>
        </div>
        <input ref={entrada} type="file" accept=".xlsx,.xlsm" hidden
          onChange={(e) => { const f = e.target.files?.[0]; if (f) onImportar(f, fecha); e.target.value = ''; }} />
      </div>

      <div className="cab-lista">
        <h3>Tus bibliotecas <span className="cuenta">{bibliotecas.length}</span></h3>
      </div>
      {bibliotecas.length > 1 && (
        <p className="nota-orden" role="note">
          <strong>El orden importa.</strong> Si el mismo ítem o recurso está en varias bibliotecas, se usa el de la que tiene el número más bajo
          (1º = se consulta primero). Cámbialo con las flechas ▲ ▼.
        </p>
      )}
      {bibliotecas.length === 0 ? (
        <p className="tenue">Aún no tienes bibliotecas. Crea una vacía o importa un Excel para vincular tus APU a los ítems.</p>
      ) : (
        <ul className="tarjetas-bib">
          {bibliotecas.map((b, i) => (
            <li key={b.id} className="tarjeta-bib">
              <div className="tb-cab">
                {bibliotecas.length > 1 && (
                  <div className="orden" role="group" aria-label={`Orden de ${b.nombre}`}>
                    <button type="button" className="flecha-orden" aria-label={`Subir ${b.nombre}`} title="Consultar antes" disabled={i === 0} onClick={() => mover(i, -1)}>▲</button>
                    <span className="puesto" title={`Se consulta en el puesto ${i + 1} de ${bibliotecas.length}`}>{i + 1}º</span>
                    <button type="button" className="flecha-orden" aria-label={`Bajar ${b.nombre}`} title="Consultar después" disabled={i === bibliotecas.length - 1} onClick={() => mover(i, 1)}>▼</button>
                  </div>
                )}
                <div className="tb-titulo">
                  <h4>{b.nombre}</h4>
                  <p className="tenue">{plural(b.total_apus, 'ítem', 'ítems')} · {plural(b.total_lineas, 'línea', 'líneas')} de análisis</p>
                </div>
              </div>

              <ul className="datos" aria-label={`Contenido de ${b.nombre}`}>
                <Dato clase="t-item" valor={b.total_apus} etiqueta="Ítems" />
                <Dato clase="t-material" valor={b.materiales} etiqueta="Materiales" />
                <Dato clase="t-mano_obra" valor={b.mano_obra} etiqueta="Mano de obra" />
                <Dato clase="t-equipo" valor={b.equipo} etiqueta="Equipo" />
              </ul>

              <div className="tb-pie">
                <button type="button" className="boton primario" onClick={() => onAbrir(b)}>Abrir y editar</button>
                <a className="boton" href={urlExportarBiblioteca(b.id)} download title="Descarga un Excel que puedes importar en otra base">Exportar a Excel</a>
                {onMensaje && <BotonPublicar tipo="biblioteca" objetoId={b.id} tituloInicial={b.nombre} onMensaje={onMensaje} />}
                <button type="button" className="boton peligro-suave" aria-label={`Eliminar la biblioteca ${b.nombre}`} onClick={() => onBorrar(b)}>Eliminar</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <EquivalenciasRecursos />
      <Confirmaciones />
    </section>
  );
}
