import { useState } from 'react';
import './documentos.css';

/** Las dos formas en que entregan una licitación: todo en el DBC, o DBC y especificaciones aparte (quizá en varias partes).
 * La usan «Nuevo proyecto» y la pestaña «Armar APU». `pideDbc` es falso cuando el proyecto ya tiene sus ítems:
 * entonces el DBC es opcional en la forma «aparte» (sirve para conocer el proyecto). */
export interface Seleccion { archivos: File[]; separados: boolean; completa: boolean; conDbc: boolean }
export const SIN_SELECCION: Seleccion = { archivos: [], separados: false, completa: false, conDbc: false };

const FORMAS = [
  { separados: false, titulo: 'Todo en el DBC', ayuda: 'El DBC ya trae las especificaciones técnicas.' },
  { separados: true, titulo: 'Documentos aparte', ayuda: 'El DBC por un lado y las especificaciones en uno o varios archivos.' },
];
const mismo = (a: File, b: File) => a.name === b.name && a.size === b.size;
const peso = (b: number) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

function Zona({ nombre, titulo, nota, varios, archivos, onAgregar, onQuitar }: {
  nombre: string; titulo: string; nota: string; varios?: boolean; archivos: File[]; onAgregar: (a: File[]) => void; onQuitar: (a: File) => void;
}) {
  const [encima, setEncima] = useState(false);
  const agregar = (lista: FileList | null) => {
    const validos = Array.from(lista ?? []).filter((a) => /\.(docx|pdf)$/i.test(a.name));
    if (validos.length) onAgregar(varios ? validos : validos.slice(0, 1));
  };
  return (
    <div className="doc-zona">
      <div className="doc-titulo"><strong>{titulo}</strong><span className="tenue">{nota}</span></div>
      <label className={encima ? 'doc-soltar encima' : 'doc-soltar'}
             onDragOver={(e) => { e.preventDefault(); setEncima(true); }} onDragLeave={() => setEncima(false)}
             onDrop={(e) => { e.preventDefault(); setEncima(false); agregar(e.dataTransfer.files); }}>
        <input type="file" aria-label={nombre} accept=".docx,.pdf" multiple={varios}
               onChange={(e) => { agregar(e.target.files); e.target.value = ''; }} />
        <span className="doc-elegir">{varios ? 'Elegir archivos' : archivos.length ? 'Cambiar archivo' : 'Elegir archivo'}</span>
        <span className="tenue">o arrástralo aquí · Word (.docx) o PDF</span>
      </label>
      {archivos.length > 0 && (
        <ul className="doc-lista">
          {archivos.map((a) => (
            <li key={`${a.name}-${a.size}`}>
              <span className="doc-tipo">{a.name.split('.').pop()?.toUpperCase()}</span>
              <span className="doc-nombre" title={a.name}>{a.name}</span>
              <span className="tenue">{peso(a.size)}</span>
              <button type="button" className="enlace" aria-label={`Quitar ${a.name}`} onClick={() => onQuitar(a)}>Quitar</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function DocumentosLicitacion({ pideDbc = true, onCambio }: { pideDbc?: boolean; onCambio: (s: Seleccion) => void }) {
  const [separados, setSeparados] = useState(false);
  const [dbc, setDbc] = useState<File[]>([]);
  const [especificaciones, setEspecificaciones] = useState<File[]>([]);

  function cambiar(s: boolean, d: File[], e: File[]) {
    setSeparados(s); setDbc(d); setEspecificaciones(e);
    const archivos = [...d, ...(s ? e : [])];
    const completa = !s ? d.length > 0 : pideDbc ? d.length > 0 && e.length > 0 : archivos.length > 0;
    onCambio({ separados: s, archivos, completa, conDbc: d.length > 0 });
  }

  return (
    <div className="doc-subida">
      <span className="doc-pregunta">¿Cómo te dieron los documentos?</span>
      <div className="modos" role="radiogroup" aria-label="Cómo te dieron los documentos">
        {FORMAS.map((f) => (
          <label key={f.titulo} className={separados === f.separados ? 'modo activo' : 'modo'}>
            <input type="radio" name="documentos" checked={separados === f.separados} onChange={() => cambiar(f.separados, dbc, especificaciones)} />
            <span><strong>{f.titulo}</strong><span className="tenue">{f.ayuda}</span></span>
          </label>
        ))}
      </div>

      <Zona nombre="DBC" titulo={separados ? 'DBC' : 'DBC con especificaciones'}
            nota={separados && !pideDbc ? 'Opcional: agrega entidad, objeto, precio referencial y plazo' : 'Obligatorio'}
            archivos={dbc} onAgregar={(a) => cambiar(separados, a, especificaciones)} onQuitar={() => cambiar(separados, [], especificaciones)} />

      {separados && (
        <Zona nombre="Especificaciones técnicas" titulo="Especificaciones técnicas" varios
              nota={pideDbc ? 'Obligatorio · puedes agregar varias partes' : 'Puedes agregar varias partes'} archivos={especificaciones}
              onAgregar={(a) => cambiar(separados, dbc, [...especificaciones, ...a.filter((n) => !especificaciones.some((y) => mismo(y, n)))])}
              onQuitar={(a) => cambiar(separados, dbc, especificaciones.filter((y) => y !== a))} />
      )}
    </div>
  );
}
