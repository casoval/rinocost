import { useEffect, useState } from 'react';
import { api, mensajeDe, type PropuestaPrecio } from '../api';
import type { ProyectoOut } from '../types';
import { Ventana } from './Ventana';
import './tabla-recursos.css';

const coma = (v: string) => v.replace('.', ',');

/** «Unificar precios»: muestra lo que se propone y solo guarda lo que la persona marca y aprueba. */
export function PropuestaPrecios({ proyectoId, onActualizar, onCerrar }: { proyectoId: number; onActualizar: (p: ProyectoOut) => void; onCerrar: () => void }) {
  const [filas, setFilas] = useState<PropuestaPrecio[] | null>(null);
  const [precios, setPrecios] = useState<Record<string, string>>({});
  const [marcas, setMarcas] = useState<Record<string, boolean>>({});
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    api.proponerPrecios(proyectoId).then((lista) => {
      setFilas(lista);
      setPrecios(Object.fromEntries(lista.map((f) => [f.clave, f.propuesto ? coma(f.propuesto) : ''])));
    }).catch((e) => setError(mensajeDe(e)));
  }, [proyectoId]);

  const aprobados = (filas ?? []).filter((f) => marcas[f.clave] && precios[f.clave]?.trim());
  const aprobar = async () => {
    setGuardando(true);
    try {
      onActualizar(await api.aprobarPrecios(proyectoId, Object.fromEntries(aprobados.map((f) => [f.clave, precios[f.clave].trim()]))));
      onCerrar();
    } catch (e) {
      setError(mensajeDe(e));
      setGuardando(false);
    }
  };

  return (
    <Ventana titulo="Revisar la unificación de precios" clase="ancha" navegar={false} onCerrar={onCerrar}>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!filas && !error && <p role="status">Buscando precios repetidos…</p>}
      {filas?.length === 0 && <p>No hay precios distintos ni incompletos que unificar.</p>}
      {filas && filas.length > 0 && (
        <>
          <p className="tenue">Marca los que apruebas. Puedes cambiar cualquier precio. Lo que no marques queda como está.</p>
          <div className="propuesta-caja">
            <table className="propuesta">
              <thead>
                <tr>
                  <th><input type="checkbox" aria-label="Marcar todos los que tienen precio"
                             checked={filas.some((f) => precios[f.clave]) && filas.every((f) => !precios[f.clave] || marcas[f.clave])}
                             onChange={(e) => setMarcas(Object.fromEntries(filas.map((f) => [f.clave, e.target.checked && !!precios[f.clave]])))} /></th>
                  <th>Recurso</th><th>Precios actuales (Bs)</th><th>Quedará en (Bs)</th>
                </tr>
              </thead>
              <tbody>
                {filas.map((f) => (
                  <tr key={f.clave}>
                    <td><input type="checkbox" aria-label={`Aprobar ${f.nombre}`} checked={!!marcas[f.clave]}
                               onChange={(e) => setMarcas({ ...marcas, [f.clave]: e.target.checked })} /></td>
                    <td>{f.nombre} <span className="tenue">({f.unidad || 'sin unidad'})</span><div className="tenue">{f.motivo}</div></td>
                    <td>{f.actuales.map(coma).join(' · ') || 'ninguno'}{f.faltan && <div className="tenue">hay ítems sin precio</div>}</td>
                    <td><input inputMode="decimal" aria-label={`Precio de ${f.nombre}`} value={precios[f.clave] ?? ''}
                               onChange={(e) => { setPrecios({ ...precios, [f.clave]: e.target.value }); setMarcas({ ...marcas, [f.clave]: !!e.target.value.trim() }); }} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p>
        <button type="button" className="boton primario" disabled={guardando || aprobados.length === 0} onClick={() => void aprobar()}>Aplicar aprobados ({aprobados.length})</button>{' '}
        <button type="button" className="boton" onClick={onCerrar}>Cancelar</button>
      </p>
    </Ventana>
  );
}
