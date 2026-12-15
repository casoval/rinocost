import type { Resumen } from './iaAdminEstado';

const MARCA = { ok: '✓', falta: '!', opcional: '○' } as const;

/** Lo primero que ve el administrador: si la IA funciona, qué falta, y el interruptor general. */
export function EstadoIa({ resumen, encendida, ocupado, onAlternar }: { resumen: Resumen; encendida: boolean; ocupado: boolean; onAlternar: () => void }) {
  return (
    <section className={`panel ia-estado ${resumen.lista ? 'lista' : 'pendiente'}`} aria-label="Estado de la IA">
      <div className="ia-estado-cabecera">
        <div>
          <h3>{resumen.titulo}</h3>
          <p className="tenue">{resumen.detalle}</p>
        </div>
        <button type="button" className={encendida ? 'boton' : 'boton primario'} disabled={ocupado} onClick={onAlternar}>
          {encendida ? 'Apagar la IA' : 'Encender la IA'}
        </button>
      </div>
      <ul className="ia-pasos">
        {resumen.pasos.map((p) => (
          <li key={p.clave} className={p.estado}>
            <span className="ia-marca" aria-hidden="true">{MARCA[p.estado]}</span>
            <span><strong>{p.titulo}</strong> <span className="tenue">{p.detalle}</span></span>
          </li>
        ))}
      </ul>
    </section>
  );
}
