import { useState } from 'react';
import type { ProyectoResumen } from '../types';
import { useTema, type Tema } from '../tema';
import logoClaro from '../assets/logo-claro.png';
import logoOscuro from '../assets/logo-oscuro.png';

export type Vista = 'proyectos' | 'nuevo' | 'bibliotecas' | 'modelos' | 'configuracion';

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

type Dibujo = 'carpeta' | 'libro' | 'calculo' | 'engranaje' | 'mas' | 'sol' | 'luna' | 'auto';
const TRAZOS: Record<Dibujo, string> = {
  carpeta: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  libro: 'M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11',
  calculo: 'M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM8 7h8M8 12h2M14 12h2M8 16h2M14 16h2',
  engranaje: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM19 12l2-1-1-3-2 .5-1.5-1.5.5-2-3-1-1 2h-2l-1-2-3 1 .5 2L6.5 8 4.5 7.5l-1 3 2 1v2l-2 1 1 3 2-.5L8 18.5l-.5 2 3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z',
  mas: 'M12 5v14M5 12h14',
  sol: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4',
  luna: 'M20 14.2A8 8 0 1 1 9.8 4a6.3 6.3 0 0 0 10.2 10.2z',
  auto: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 3v18M12 3a9 9 0 0 1 0 18z',
};

function Icono({ forma }: { forma: Dibujo }) {
  return (
    <svg className="lat-icono" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRAZOS[forma]} />
    </svg>
  );
}

interface Seccion {
  titulo: string;
  nota?: string;
  opciones: { id: Vista; titulo: string; ayuda: string; icono: Dibujo }[];
}

const SECCIONES: Seccion[] = [
  {
    titulo: 'Mis herramientas',
    nota: 'Las usas dentro de tus proyectos',
    opciones: [
      { id: 'bibliotecas', titulo: 'Bibliotecas', ayuda: 'Ítems y materiales propios', icono: 'libro' },
      { id: 'modelos', titulo: 'Modelos de cálculo', ayuda: 'Cómo se calcula el precio', icono: 'calculo' },
    ],
  },
  {
    titulo: 'Ajustes',
    opciones: [{ id: 'configuracion', titulo: 'Configuración', ayuda: 'Datos de tu empresa', icono: 'engranaje' }],
  },
];

const MUCHOS = 6; // con más proyectos que esto aparece el filtro

const TEMAS: { id: Tema; texto: string; icono: Dibujo; ayuda: string }[] = [
  { id: 'auto', texto: 'Auto', icono: 'auto', ayuda: 'Igual que tu dispositivo' },
  { id: 'claro', texto: 'Claro', icono: 'sol', ayuda: 'Vista clara' },
  { id: 'oscuro', texto: 'Oscuro', icono: 'luna', ayuda: 'Vista oscura' },
];

interface Props {
  vista: Vista;
  onCambiar: (v: Vista) => void;
  abierto: boolean;
  onAlternar: () => void;
  proyectos: ProyectoResumen[];
  actualId: number | null;
  onAbrir: (id: number) => void;
  onInicio: () => void;
}

export function MenuLateral({ vista, onCambiar, abierto, onAlternar, proyectos, actualId, onAbrir, onInicio }: Props) {
  const [filtro, setFiltro] = useState('');
  const [tema, elegirTema] = useTema();
  const q = filtro.trim().toLowerCase();
  const visibles = q ? proyectos.filter((p) => `${p.nombre} ${p.entidad ?? ''}`.toLowerCase().includes(q)) : proyectos;

  return (
    <>
      <button type="button" className="boton hamburguesa" aria-expanded={abierto} aria-controls="menu-lateral" onClick={onAlternar}>
        {abierto ? 'Cerrar menú' : 'Menú'}
      </button>
      <aside id="menu-lateral" className={abierto ? 'lateral abierto' : 'lateral'}>
        <div className="marca">
          <h1>
            {/* Se muestra uno u otro según la vista (el CSS oculta el que no corresponde) */}
            <img className="logo logo-claro" src={logoClaro} width={720} height={175} alt="RinoCost: presupuesta, planifica, ahorra" />
            <img className="logo logo-oscuro" src={logoOscuro} width={720} height={168} alt="RinoCost: presupuesta, planifica, ahorra" />
          </h1>
        </div>

        <button type="button" className={vista === 'nuevo' ? 'lat-nuevo activo' : 'lat-nuevo'} onClick={() => onCambiar('nuevo')}>
          <Icono forma="mas" /> Nuevo proyecto
        </button>

        <nav aria-label="Secciones de la aplicación" className="lat-nav">
          <section className="lat-seccion" aria-labelledby="lat-t-proyectos">
            <div className="lat-cab">
              <h2 id="lat-t-proyectos">Mis proyectos{proyectos.length > 0 && <span className="lat-cuenta">{proyectos.length}</span>}</h2>
              <button type="button" className="lat-enlace" onClick={onInicio}>Ver todos</button>
            </div>
            {proyectos.length > MUCHOS && (
              <input type="search" className="lat-filtro" value={filtro} onChange={(e) => setFiltro(e.target.value)}
                     placeholder="Filtrar proyectos" aria-label="Filtrar proyectos" />
            )}
            {proyectos.length === 0 ? (
              <p className="lat-vacio">Aún no hay proyectos. Crea uno con el botón amarillo.</p>
            ) : (
              <ul className="lat-proyectos">
                {visibles.map((p) => (
                  <li key={p.id}>
                    <button type="button" className={vista === 'proyectos' && actualId === p.id ? 'proyecto activo' : 'proyecto'}
                            aria-current={vista === 'proyectos' && actualId === p.id ? 'page' : undefined} onClick={() => onAbrir(p.id)}
                            title={p.nombre}>
                      <Icono forma="carpeta" />
                      <span className="lat-texto">
                        <strong>{p.nombre}</strong>
                        <span className="tenue">{p.total_items} ítems · Bs {formato.format(Number(p.total))}</span>
                      </span>
                    </button>
                  </li>
                ))}
                {visibles.length === 0 && <li className="lat-vacio">Ningún proyecto coincide.</li>}
              </ul>
            )}
          </section>

          {SECCIONES.map((s) => (
            <section key={s.titulo} className="lat-seccion" aria-label={s.titulo}>
              <div className="lat-cab"><h2>{s.titulo}</h2></div>
              {s.nota && <p className="lat-nota">{s.nota}</p>}
              <ul className="menu">
                {s.opciones.map((o) => (
                  <li key={o.id}>
                    <button type="button" className={vista === o.id ? 'opcion activa' : 'opcion'}
                            aria-current={vista === o.id ? 'page' : undefined} onClick={() => onCambiar(o.id)}>
                      <Icono forma={o.icono} />
                      <span className="lat-texto"><strong>{o.titulo}</strong><span className="tenue">{o.ayuda}</span></span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </nav>

        <div className="lat-tema" role="radiogroup" aria-label="Apariencia">
          <span className="lat-tema-titulo">Apariencia</span>
          <div className="lat-tema-opciones">
            {TEMAS.map((t) => (
              <button key={t.id} type="button" role="radio" aria-checked={tema === t.id} title={t.ayuda}
                      className={tema === t.id ? 'lat-tema-op activo' : 'lat-tema-op'} onClick={() => elegirTema(t.id)}>
                <Icono forma={t.icono} /> {t.texto}
              </button>
            ))}
          </div>
        </div>
      </aside>
    </>
  );
}
