import { useEffect, useRef, useState } from 'react';
import { URL_PLANTILLA } from '../api';
import type { BibliotecaOut } from '../types';
import { Confirmaciones } from './Confirmaciones';
import { EquivalenciasRecursos } from './EquivalenciasRecursos';

interface Props {
  bibliotecas: BibliotecaOut[];
  onImportar: (archivo: File) => void;
  onBorrar: (b: BibliotecaOut) => void;
  onCrear: (nombre: string) => void;
  onAbrir: (b: BibliotecaOut) => void;
  onPrioridad: (b: BibliotecaOut, prioridad: number) => void;
}

/** Número de prioridad de una biblioteca: se guarda al salir del campo o con Enter. */
function Prioridad({ b, onGuardar }: { b: BibliotecaOut; onGuardar: (n: number) => void }) {
  const [texto, setTexto] = useState(String(b.prioridad));
  useEffect(() => setTexto(String(b.prioridad)), [b.prioridad]);
  const guardar = () => {
    const n = Number(texto);
    if (Number.isInteger(n) && n >= 1 && n <= 9999 && n !== b.prioridad) onGuardar(n); else setTexto(String(b.prioridad));
  };
  return (
    <label className="prioridad-bib" title="1 = la primera que se consulta. Si un recurso o un ítem está en varias bibliotecas, gana la de menor número.">
      Prioridad
      <input className="mini" inputMode="numeric" value={texto} aria-label={`Prioridad de ${b.nombre}`} onChange={(e) => setTexto(e.target.value)}
             onBlur={guardar} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
    </label>
  );
}

export function Bibliotecas({ bibliotecas, onImportar, onBorrar, onCrear, onAbrir, onPrioridad }: Props) {
  const entrada = useRef<HTMLInputElement>(null);
  const [nombre, setNombre] = useState('');
  return (
    <section aria-labelledby="t-bib">
      <h2 id="t-bib">Mis bibliotecas</h2>
      <p className="tenue">Cada biblioteca es una base de APU y recursos independiente. Se COPIAN al proyecto: editarlas ahí no las altera. El <strong>número de prioridad</strong> (1 = la primera) decide qué biblioteca gana cuando el mismo recurso o ítem está en varias.</p>
      <form className="acciones" onSubmit={(e) => { e.preventDefault(); if (nombre.trim()) { onCrear(nombre.trim()); setNombre(''); } }}>
        <input className="campo" aria-label="Nombre de la biblioteca nueva" placeholder="Nombre de tu nueva biblioteca" value={nombre} onChange={(e) => setNombre(e.target.value)} />
        <button type="submit" className="boton primario" disabled={!nombre.trim()}>Crear biblioteca vacía</button>
      </form>
      <p className="acciones">
        <button type="button" className="boton" onClick={() => entrada.current?.click()}>Importar biblioteca (Excel)</button>
        <a className="enlace-simple" href={URL_PLANTILLA}>Descargar plantilla de Excel</a>
      </p>
      <input ref={entrada} type="file" accept=".xlsx,.xlsm" hidden
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onImportar(f); e.target.value = ''; }} />
      {bibliotecas.length === 0 ? (
        <p className="tenue">Aún no hay bibliotecas. Carga una para vincular tus APU a los ítems.</p>
      ) : (
        <ul className="lista-tarjetas">
          {bibliotecas.map((b) => (
            <li key={b.id} className="fila-biblioteca">
              <span><strong>{b.nombre}</strong> <span className="tenue">{b.total_apus} ítems · {b.total_lineas} líneas</span></span>
              <Prioridad b={b} onGuardar={(n) => onPrioridad(b, n)} />
              <button type="button" className="boton chico" onClick={() => onAbrir(b)}>Abrir y editar</button>
              <button type="button" className="quitar" aria-label={`Eliminar la biblioteca ${b.nombre}`} onClick={() => onBorrar(b)}>×</button>
            </li>
          ))}
        </ul>
      )}
      <EquivalenciasRecursos />
      <Confirmaciones />
    </section>
  );
}
