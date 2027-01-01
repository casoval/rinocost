import { useState } from 'react';

/** Las dos formas en que entregan una licitación: todo en el DBC, o DBC y especificaciones aparte (quizá en varias partes).
 * La usan «Nuevo proyecto» y la pestaña «Armar APU». `pideDbc` es falso cuando el proyecto ya tiene sus ítems. */
export interface Seleccion { archivos: File[]; separados: boolean; completa: boolean }

export function DocumentosLicitacion({ pideDbc = true, onCambio }: { pideDbc?: boolean; onCambio: (s: Seleccion) => void }) {
  const [separados, setSeparados] = useState(false);
  const [dbc, setDbc] = useState<File[]>([]);
  const [especificaciones, setEspecificaciones] = useState<File[]>([]);

  function cambiar(s: boolean, d: File[], e: File[]) {
    setSeparados(s); setDbc(d); setEspecificaciones(e);
    const conDbc = !s || pideDbc;
    onCambio({ separados: s, archivos: [...(conDbc ? d : []), ...(s ? e : [])], completa: (!conDbc || d.length > 0) && (!s || e.length > 0) });
  }

  return (
    <div className="nuevo-campo">
      <span>¿Cómo te dieron los documentos?</span>
      <label><input type="radio" name="documentos" checked={!separados} onChange={() => cambiar(false, dbc, especificaciones)} /> El DBC trae las especificaciones técnicas</label>
      <label><input type="radio" name="documentos" checked={separados} onChange={() => cambiar(true, dbc, especificaciones)} /> El DBC y las especificaciones están aparte</label>

      {(!separados || pideDbc) && (
        <>
          <span>{separados ? 'DBC (Word .docx o PDF) *' : 'DBC con especificaciones (Word .docx o PDF) *'}</span>
          <input type="file" aria-label="DBC" accept=".docx,.pdf" onChange={(e) => cambiar(separados, Array.from(e.target.files ?? []), especificaciones)} />
          {dbc.map((a) => <span key={a.name} className="tenue">{a.name}</span>)}
        </>
      )}

      {separados && (
        <>
          <span>Especificaciones técnicas (puedes agregar varios archivos) *</span>
          <input type="file" multiple aria-label="Especificaciones técnicas" accept=".docx,.pdf"
                 onChange={(e) => {
                   const nuevos = Array.from(e.target.files ?? []).filter((n) => !especificaciones.some((y) => y.name === n.name && y.size === n.size));
                   e.target.value = '';
                   cambiar(separados, dbc, [...especificaciones, ...nuevos]);
                 }} />
          {especificaciones.map((a) => (
            <span key={`${a.name}-${a.size}`} className="tenue">
              {a.name}{' '}
              <button type="button" className="enlace" aria-label={`Quitar ${a.name}`}
                      onClick={() => cambiar(separados, dbc, especificaciones.filter((y) => y !== a))}>Quitar</button>
            </span>
          ))}
        </>
      )}
    </div>
  );
}
