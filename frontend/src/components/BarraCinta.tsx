import type { ReactNode } from 'react';
import { IconoC, useGruposCinta, type IconoCinta } from '../cintaContexto';

export interface PestanaCinta { id: string; texto: string; icono: IconoCinta; cuenta?: number; destacada?: boolean }

interface Props {
  pestanas: PestanaCinta[];
  activa: string;
  onPestana: (id: string) => void;
  /** Lo que está abierto ahora (proyecto o plantilla), a la derecha de las pestañas. */
  contexto: string | null;
  logo: ReactNode;
  ajustes: ReactNode;
}

/** Barra superior «tipo cinta»: pestañas arriba y, debajo, los botones con ícono de la pestaña elegida. */
export function BarraCinta({ pestanas, activa, onPestana, contexto, logo, ajustes }: Props) {
  const { grupos, ejecutar } = useGruposCinta();
  const actual = pestanas.find((p) => p.id === activa);
  return (
    <>
      <div className="cinta-pestanas" role="tablist" aria-label="Secciones de la aplicación">
        <div className="marca">{logo}</div>
        {pestanas.map((p) => (
          <button key={p.id} type="button" role="tab" aria-selected={activa === p.id} title={p.texto}
                  className={['cinta-pestana', activa === p.id && 'activa', p.destacada && 'destacada'].filter(Boolean).join(' ')}
                  onClick={() => onPestana(p.id)}>
            <IconoC forma={p.icono} tam={15} />
            <span>{p.texto}</span>
            {p.cuenta !== undefined && p.cuenta > 0 && <span className="lat-cuenta">{p.cuenta}</span>}
          </button>
        ))}
        {contexto && <span className="cinta-contexto" title={contexto}>{contexto}</span>}
        {ajustes}
      </div>
      <div className="cinta-panel" role="tabpanel" aria-label={`Acciones de ${actual?.texto ?? 'la sección'}`}>
        {grupos.map((g) => (
          <div key={`${g.clave}:${g.titulo}`} className="cinta-grupo" role="group" aria-label={g.titulo}>
            <div className="cinta-botones">
              {g.comandos.map((c) => (
                <button key={c.id} type="button" title={c.ayuda ?? c.titulo} disabled={c.deshabilitado} aria-pressed={c.activo === undefined ? undefined : c.activo}
                        className={['cinta-cmd', c.activo && 'activo', c.peligro && 'peligro', c.destacado && 'destacado'].filter(Boolean).join(' ')}
                        onClick={() => ejecutar(g.clave, c.id)}>
                  <span className="cinta-cmd-ico">
                    <IconoC forma={c.icono} />
                    {c.insignia !== undefined && c.insignia > 0 && <span className="cinta-insignia">{c.insignia}</span>}
                  </span>
                  <span className="cinta-etiqueta">{c.titulo}</span>
                </button>
              ))}
            </div>
            <div className="cinta-grupo-titulo">{g.titulo}</div>
          </div>
        ))}
      </div>
    </>
  );
}
