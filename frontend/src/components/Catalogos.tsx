import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { BibliotecaOut, GrupoOut, UnidadOut } from '../types';
import { confirmar } from '../avisos';
import { EquivalenciasRecursos } from './EquivalenciasRecursos';
import './catalogos.css';

const TIPOS: Record<string, string> = { item: 'Ítems', material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo' };
const SECCIONES = { unidades: 'Unidades', categorias: 'Categorías', equivalencias: 'Equivalencias' } as const;

export function Catalogos({ bibliotecas }: { bibliotecas: BibliotecaOut[] }) {
  const [seccion, setSeccion] = useState<keyof typeof SECCIONES>('unidades');
  return (
    <section className="catalogos">
      <h2>Catálogos</h2>
      <div className="catalogos-pestanas" role="tablist">
        {(Object.keys(SECCIONES) as (keyof typeof SECCIONES)[]).map((id) => (
          <button key={id} type="button" role="tab" aria-selected={seccion === id} className="boton" onClick={() => setSeccion(id)}>{SECCIONES[id]}</button>
        ))}
      </div>
      {seccion === 'unidades' && <Unidades />}
      {seccion === 'categorias' && <Categorias bibliotecas={bibliotecas} />}
      {seccion === 'equivalencias' && <EquivalenciasRecursos />}
    </section>
  );
}

function Unidades() {
  const [lista, setLista] = useState<UnidadOut[]>([]);
  const [tipo, setTipo] = useState('material');
  const [editando, setEditando] = useState<number | null>(null);
  const [simbolo, setSimbolo] = useState('');
  const [nombre, setNombre] = useState('');
  const [error, setError] = useState('');
  const cargar = () => api.edUnidades().then(setLista).catch((e) => setError(mensajeDe(e)));
  useEffect(() => { void cargar(); }, []);

  const limpiar = () => { setEditando(null); setSimbolo(''); setNombre(''); };
  const hacer = async (accion: () => Promise<unknown>) => {
    try { setError(''); await accion(); limpiar(); await cargar(); } catch (e) { setError(mensajeDe(e)); }
  };
  const guardar = () => simbolo.trim() && void hacer(() => (editando === null || editando < 0  // sin registro todavía: al guardar se crea
    ? api.edCrearUnidad({ tipo, simbolo, nombre }) : api.edCambiarUnidad(editando, { tipo, simbolo, nombre })));

  return (
    <div className="panel">
      <div className="catalogos-fila">
        <select value={tipo} aria-label="Tipo" onChange={(e) => { setTipo(e.target.value); limpiar(); }}>
          {Object.entries(TIPOS).map(([id, t]) => <option key={id} value={id}>{t}</option>)}
        </select>
        <input value={simbolo} onChange={(e) => setSimbolo(e.target.value)} placeholder="Símbolo (m2)" aria-label="Símbolo" maxLength={20}
          disabled={lista.some((u) => u.id === editando && !!u.usos)} />
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Descripción" aria-label="Descripción" maxLength={60} />
        <button type="button" className="boton primario" disabled={!simbolo.trim()} onClick={guardar}>{editando === null ? 'Agregar unidad' : 'Guardar cambios'}</button>
        {editando !== null && <button type="button" className="boton" onClick={limpiar}>Cancelar</button>}
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <p className="tenue">Cada forma de escribir es una unidad distinta. Las de la aplicación son fijas. Las tuyas en uso no se pueden borrar ni cambiar de símbolo (sí de descripción).</p>
      <table className="tabla-apu">
        <thead><tr><th>Símbolo</th><th>Descripción</th><th>Origen</th><th>Uso</th><th /></tr></thead>
        <tbody>
          {lista.filter((u) => u.tipo === tipo).map((u) => (
            <tr key={u.id}>
              <td>{u.simbolo}</td>
              <td>{u.nombre ?? ''}</td>
              <td>{u.predefinida ? 'De la aplicación' : 'Tuya'}</td>
              <td>{u.usos ? `En uso (${u.usos})` : '—'}</td>
              <td className="num">
                {!u.predefinida && (
                  <>
                    <button type="button" className="boton chico" onClick={() => { setEditando(u.id); setSimbolo(u.simbolo); setNombre(u.nombre ?? ''); }}>Editar</button>{' '}
                    <button type="button" className="boton chico peligro" disabled={!!u.usos} title={u.usos ? 'Está en uso: no se puede borrar' : undefined} onClick={async () => {
                      if (await confirmar(`¿Borrar la unidad «${u.simbolo}» del catálogo?`)) await hacer(() => api.edBorrarUnidad(u.id));
                    }}>Borrar</button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Categorias({ bibliotecas }: { bibliotecas: BibliotecaOut[] }) {
  const [bid, setBid] = useState<number | null>(bibliotecas[0]?.id ?? null);
  const [grupos, setGrupos] = useState<GrupoOut[]>([]);
  const [nuevo, setNuevo] = useState('');
  const [error, setError] = useState('');
  const actual = bid ?? bibliotecas[0]?.id ?? null;
  const cargar = async () => { if (actual !== null) setGrupos(await api.edGrupos(actual)); };
  useEffect(() => { setGrupos([]); cargar().catch((e) => setError(mensajeDe(e))); }, [actual]);
  const hacer = async (accion: () => Promise<unknown>) => {
    try { setError(''); await accion(); await cargar(); } catch (e) { setError(mensajeDe(e)); await cargar().catch(() => {}); }
  };
  if (actual === null) return <p className="tenue">Las categorías pertenecen a una biblioteca. Crea una en «Bibliotecas».</p>;

  const filas = (padre: number | null, nivel: number): { g: GrupoOut; nivel: number }[] =>
    grupos.filter((g) => g.padre_id === padre).flatMap((g) => [{ g, nivel }, ...filas(g.id, nivel + 1)]);

  return (
    <div className="panel">
      <div className="catalogos-fila">
        <select value={actual} aria-label="Biblioteca" onChange={(e) => setBid(Number(e.target.value))}>
          {bibliotecas.map((b) => <option key={b.id} value={b.id}>{b.nombre}</option>)}
        </select>
        <input value={nuevo} onChange={(e) => setNuevo(e.target.value)} placeholder="Nueva categoría" aria-label="Nueva categoría" />
        <button type="button" className="boton primario" disabled={!nuevo.trim()}
                onClick={() => void hacer(async () => { await api.edCrearGrupo(actual, nuevo.trim(), null); setNuevo(''); })}>Agregar categoría</button>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {grupos.length === 0 && <p className="tenue">Esta biblioteca no tiene categorías.</p>}
      <table className="tabla-apu">
        <tbody>
          {filas(null, 0).map(({ g, nivel }) => (
            <tr key={g.id}>
              <td style={{ paddingLeft: 8 + nivel * 20 }}>
                <input key={g.nombre} className="catalogos-nombre" defaultValue={g.nombre} aria-label={`Nombre de ${g.nombre}`}
                       onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
                       onBlur={(e) => {
                         const v = e.currentTarget.value.trim();
                         if (v && v !== g.nombre) void hacer(() => api.edCambiarGrupo(g.id, { nombre: v }));
                         else e.currentTarget.value = g.nombre;
                       }} />
              </td>
              <td>{g.items} {g.items === 1 ? 'ítem' : 'ítems'}</td>
              <td className="num">
                <button type="button" className="boton chico peligro" onClick={async () => {
                  if (await confirmar(`¿Borrar la categoría «${g.nombre}»? Los ítems no se borran.`)) await hacer(() => api.edBorrarGrupo(g.id));
                }}>Borrar</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
