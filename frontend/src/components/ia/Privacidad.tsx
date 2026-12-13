import { useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConsentimientoIa, NivelAcceso } from '../../tiposIa';
import type { ProyectoResumen } from '../../types';
import { ACCESO } from './formatoIa';

interface Props {
  consentimiento: ConsentimientoIa;
  proyectos: ProyectoResumen[];
  /** Primera vez: se muestra como bienvenida, antes de poder conversar. */
  inicial?: boolean;
  onGuardado: (c: ConsentimientoIa) => void;
}

/** Aceptar cómo se tratan los datos y elegir cuánto puede ver el asistente. Sin aceptar no hay IA. */
export function Privacidad({ consentimiento, proyectos, inicial = false, onGuardado }: Props) {
  const [acepto, setAcepto] = useState(consentimiento.aceptado);
  const [nivel, setNivel] = useState<NivelAcceso>(consentimiento.aceptado ? consentimiento.nivel_acceso : 1);
  const [propone, setPropone] = useState(consentimiento.permite_propuestas);
  const [excluidos, setExcluidos] = useState<Set<number>>(new Set(consentimiento.proyectos_excluidos));
  const [ocupado, setOcupado] = useState(false);
  const [msg, setMsg] = useState<{ texto: string; error: boolean } | null>(null);

  const alternar = (id: number) => { setExcluidos((a) => { const n = new Set(a); if (n.has(id)) n.delete(id); else n.add(id); return n; }); setMsg(null); };

  async function guardar(aceptar: boolean) {
    setOcupado(true);
    try {
      const c = await api.iaFijarConsentimiento({ aceptar, nivel_acceso: nivel, proyectos_excluidos: [...excluidos], permite_propuestas: propone && nivel > 0 });
      onGuardado(c);
      setMsg({ texto: aceptar ? 'Guardado.' : 'Listo: el asistente quedó desactivado y sin acceso a tus datos.', error: false });
    } catch (e) { setMsg({ texto: mensajeDe(e), error: true }); } finally { setOcupado(false); }
  }

  return (
    <div className="ia-privacidad panel">
      {inicial && <h3>Antes de empezar</h3>}
      <p>
        Para responderte, el asistente envía a <strong>Google (Gemini)</strong> lo que le escribes o le dices (notas de voz y llamadas) y, según el acceso que elijas abajo, los datos de tus
        proyectos que necesite consultar. Tú decides cuánto puede ver; puedes cambiarlo o desactivarlo cuando quieras.
      </p>
      <p className="tenue">El asistente <strong>nunca cambia nada por su cuenta</strong>. Si le permites proponer, deja propuestas que tú revisas y apruebas, y puedes deshacerlas.</p>

      <fieldset className="ia-acceso">
        <legend>¿Cuánto puede ver el asistente?</legend>
        {ACCESO.map((a) => (
          <label key={a.nivel} className={nivel === a.nivel ? 'ia-opcion activa' : 'ia-opcion'}>
            <input type="radio" name="acceso" checked={nivel === a.nivel} onChange={() => { setNivel(a.nivel); setMsg(null); }} />
            <span><strong>{a.titulo}</strong><small>{a.ayuda}</small></span>
          </label>
        ))}
      </fieldset>

      {nivel > 0 && (
        <label className="adm-check ia-acepto">
          <input type="checkbox" checked={propone} onChange={(e) => { setPropone(e.target.checked); setMsg(null); }} />
          <span><strong>Permitir que la IA proponga cambios</strong> a mis presupuestos (módulos, ítems, cantidades). Nada se aplica sin que yo lo apruebe.</span>
        </label>
      )}

      {nivel > 0 && proyectos.length > 0 && (
        <fieldset className="ia-excluir">
          <legend>Proyectos que el asistente nunca podrá leer</legend>
          <div className="ia-excluir-lista">
            {proyectos.map((p) => (
              <label key={p.id} className="adm-check"><input type="checkbox" checked={excluidos.has(p.id)} onChange={() => alternar(p.id)} /> {p.nombre}</label>
            ))}
          </div>
        </fieldset>
      )}

      <label className="adm-check ia-acepto">
        <input type="checkbox" checked={acepto} onChange={(e) => { setAcepto(e.target.checked); setMsg(null); }} />
        <span>Entiendo y acepto que mis mensajes y los datos que el asistente consulte se envíen a Google para procesarlos.</span>
      </label>

      <div className="adm-pie-fila">
        <button type="button" className="boton primario" disabled={ocupado || !acepto} onClick={() => void guardar(true)}>{inicial ? 'Aceptar y activar el asistente' : 'Guardar'}</button>
        {consentimiento.aceptado && <button type="button" className="boton" disabled={ocupado} onClick={() => void guardar(false)}>Desactivar el asistente</button>}
        {msg && <span className={msg.error ? 'adm-error-linea' : 'tenue'} role={msg.error ? 'alert' : 'status'}>{msg.texto}</span>}
      </div>
    </div>
  );
}
