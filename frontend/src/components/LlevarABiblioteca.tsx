import { useState } from 'react';
import { api, mensajeDe } from '../api';
import type { BibliotecaOut, ProyectoOut, RevisionBib } from '../types';
import { Ventana } from './Ventana';

const ITEM = { nuevo: 'Nuevo', existe: 'Ya está', parecido: 'Hay uno parecido' };
const RECURSO = { nuevo: 'Nuevo', igual: 'Igual', precio_distinto: 'Precio distinto', parecido: 'Parecido' };

interface Props { proyecto: ProyectoOut; bibliotecas: BibliotecaOut[]; onCerrar: () => void; onGuardado: () => void }

/** Paso 1: elegir biblioteca e ítems. Paso 2: revisar qué es nuevo o repetido y decidir los precios. */
export function LlevarABiblioteca({ proyecto, bibliotecas, onCerrar, onGuardado }: Props) {
  const items = proyecto.modulos.flatMap((m) => m.items);
  const [bid, setBid] = useState(bibliotecas[0].id);
  const [marcados, setMarcados] = useState<number[]>([]);
  const [rev, setRev] = useState<RevisionBib | null>(null);
  const [accItems, setAccItems] = useState<Record<number, string>>({});
  const [accRec, setAccRec] = useState<Record<string, string>>({});
  const [mensaje, setMensaje] = useState('');
  const [ocupado, setOcupado] = useState(false);

  async function hacer(f: () => Promise<void>) {
    setOcupado(true); setMensaje('');
    try { await f(); } catch (e) { setMensaje(mensajeDe(e)); } finally { setOcupado(false); }
  }
  const revisar = () => hacer(async () => {
    const r = await api.revisarABiblioteca(proyecto.id, bid, marcados);
    setAccItems(Object.fromEntries(r.items.map((i) => [i.item_id, i.estado === 'existe' ? 'omitir' : 'crear'])));
    setAccRec(Object.fromEntries(r.recursos.map((x) => [x.clave, x.estado === 'nuevo' ? 'aparte' : 'biblioteca'])));
    setRev(r);
  });
  const guardar = () => hacer(async () => {
    const r = await api.guardarABiblioteca(proyecto.id, bid, accItems, accRec);
    onGuardado(); setRev(null); setMarcados([]);
    setMensaje(`${r.guardados} ítem(s) guardado(s) en la biblioteca.`);
  });

  return (
    <Ventana titulo="Guardar en biblioteca" clase="ancha" navegar={false} onCerrar={onCerrar}
      pie={<div className="acciones">
        {rev && <button type="button" className="boton" onClick={() => setRev(null)}>← Volver</button>}
        {rev
          ? <button type="button" className="boton primario" disabled={ocupado} onClick={() => void guardar()}>Guardar</button>
          : <button type="button" className="boton primario" disabled={ocupado || marcados.length === 0} onClick={() => void revisar()}>Revisar {marcados.length || ''}</button>}
      </div>}>
      {mensaje && <p role="status">{mensaje}</p>}
      {!rev ? (<>
        <label>Biblioteca{' '}
          <select value={bid} onChange={(e) => setBid(Number(e.target.value))}>
            {bibliotecas.map((b) => <option key={b.id} value={b.id}>{b.nombre}</option>)}
          </select>
        </label>
        <p><label><input type="checkbox" checked={items.length > 0 && marcados.length === items.length}
          onChange={(e) => setMarcados(e.target.checked ? items.map((i) => i.id) : [])} /> Todos los ítems</label></p>
        {items.map((i) => (
          <p key={i.id}><label><input type="checkbox" checked={marcados.includes(i.id)}
            onChange={() => setMarcados((m) => m.includes(i.id) ? m.filter((x) => x !== i.id) : [...m, i.id])} /> {i.numero}. {i.descripcion} ({i.unidad})</label></p>
        ))}
      </>) : (<>
        <h4>Ítems</h4>
        <div className="tabla-caja"><table className="tabla-apu">
          <thead><tr><th>Ítem del proyecto</th><th>En la biblioteca</th><th>Qué hacer</th></tr></thead>
          <tbody>{rev.items.map((i) => (
            <tr key={i.item_id}>
              <td>{i.numero}. {i.descripcion}{i.lineas === 0 && <small> (sin análisis)</small>}</td>
              <td>{ITEM[i.estado]}{i.en_biblioteca && <small>: {i.en_biblioteca}</small>}</td>
              <td><select value={accItems[i.item_id]} onChange={(e) => setAccItems({ ...accItems, [i.item_id]: e.target.value })}>
                <option value="crear">{i.estado === 'nuevo' ? 'Agregar' : 'Agregar como otro ítem'}</option>
                {i.en_biblioteca && <option value="reemplazar">Reemplazar su análisis</option>}
                <option value="omitir">No llevar</option>
              </select></td>
            </tr>
          ))}</tbody>
        </table></div>
        <h4>Recursos y precios</h4>
        <div className="tabla-caja"><table className="tabla-apu">
          <thead><tr><th>Recurso</th><th className="num">Precio proyecto</th><th>En la biblioteca</th><th className="num">Precio biblioteca</th><th>Qué hacer</th></tr></thead>
          <tbody>{rev.recursos.map((r) => (
            <tr key={r.clave}>
              <td>{r.nombre} ({r.unidad})</td>
              <td className="num">{r.precio ?? '—'}</td>
              <td>{RECURSO[r.estado]}{r.en_biblioteca && <small>: {r.en_biblioteca}</small>}</td>
              <td className="num">{r.precio_biblioteca ?? '—'}</td>
              <td>{r.estado === 'nuevo' ? 'Se agrega con su precio' : (
                <select value={accRec[r.clave]} onChange={(e) => setAccRec({ ...accRec, [r.clave]: e.target.value })}>
                  <option value="biblioteca">Usar el de la biblioteca</option>
                  {r.estado !== 'igual' && <option value="actualizar">Llevar mi precio a la biblioteca</option>}
                  {r.estado !== 'igual' && <option value="aparte">Guardar aparte (precio diferenciado)</option>}
                </select>
              )}</td>
            </tr>
          ))}</tbody>
        </table></div>
        <p className="tenue">«Llevar mi precio» también cambia los demás ítems de esa biblioteca que usan el recurso. Los proyectos ya creados no cambian.</p>
      </>)}
    </Ventana>
  );
}
