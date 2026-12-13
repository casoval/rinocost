import { Fragment, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import type { CountryCode } from 'libphonenumber-js/max';
import { buscarPaises, GRUPOS, paisPorCodigo, urlBandera, type Pais } from '../paises';
import './selectorPais.css';

interface Props {
  valor: CountryCode | '';
  alElegir: (codigo: CountryCode) => void;
  /** «prefijo»: el botón muestra la bandera y «+591» (para el celular). «nombre»: bandera y nombre del país (para el país de residencia). */
  modo: 'prefijo' | 'nombre';
  /** Nombre accesible del selector, p. ej. «País del celular». */
  etiqueta: string;
  id?: string;
  placeholder?: string;
  deshabilitado?: boolean;
}

function Bandera({ codigo }: { codigo: string }) {
  // Decorativa: el nombre del país está escrito al lado. Con width/height la lista no «salta» al cargar cada imagen.
  return <img className="pais-bandera" src={urlBandera(codigo)} alt="" width={24} height={18} loading="lazy" decoding="async" />;
}

/** Desplegable de países con bandera y buscador (por nombre, código o prefijo). El `<select>` nativo no puede mostrar imágenes. */
export function SelectorPais({ valor, alElegir, modo, etiqueta, id, placeholder = 'Elige tu país', deshabilitado }: Props) {
  const [abierto, setAbierto] = useState(false);
  const [consulta, setConsulta] = useState('');
  const [activo, setActivo] = useState(0);
  const raiz = useRef<HTMLDivElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const campo = useRef<HTMLInputElement>(null);
  const idLista = useId();

  const hayConsulta = consulta.trim() !== '';
  const grupos = useMemo(() => (hayConsulta ? [{ titulo: '', paises: buscarPaises(consulta) }] : GRUPOS), [consulta, hayConsulta]);
  const planas = useMemo(() => grupos.flatMap((g) => g.paises), [grupos]);
  const actual = paisPorCodigo(valor);
  const idOpcion = (p: Pais) => `${idLista}-${p.codigo}`;

  // Al abrir: lista completa, resaltado el país elegido y el cursor en el buscador.
  useEffect(() => {
    if (!abierto) return;
    setConsulta('');
    setActivo(Math.max(0, GRUPOS.flatMap((g) => g.paises).findIndex((p) => p.codigo === valor)));
    campo.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- solo al abrir
  }, [abierto]);

  // Cerrar al tocar fuera.
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: PointerEvent) => { if (raiz.current && !raiz.current.contains(e.target as Node)) setAbierto(false); };
    document.addEventListener('pointerdown', fuera);
    return () => document.removeEventListener('pointerdown', fuera);
  }, [abierto]);

  // Mantener a la vista la opción resaltada con las flechas.
  useEffect(() => {
    if (!abierto) return;
    const p = planas[activo];
    if (p) document.getElementById(idOpcion(p))?.scrollIntoView({ block: 'nearest' });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- idOpcion depende solo de idLista
  }, [activo, abierto, planas]);

  function elegir(p: Pais) {
    alElegir(p.codigo);
    setAbierto(false);
    boton.current?.focus();
  }

  function teclas(e: KeyboardEvent<HTMLInputElement>) {
    const ultimo = planas.length - 1;
    switch (e.key) {
      case 'ArrowDown': e.preventDefault(); setActivo((a) => Math.min(ultimo, a + 1)); break;
      case 'ArrowUp': e.preventDefault(); setActivo((a) => Math.max(0, a - 1)); break;
      case 'Home': if (e.ctrlKey) { e.preventDefault(); setActivo(0); } break;
      case 'End': if (e.ctrlKey) { e.preventDefault(); setActivo(Math.max(0, ultimo)); } break;
      case 'Enter': e.preventDefault(); if (planas[activo]) elegir(planas[activo]!); break;   // Enter no envía el formulario
      case 'Escape': e.preventDefault(); e.stopPropagation(); setAbierto(false); boton.current?.focus(); break;
      case 'Tab': setAbierto(false); break;
    }
  }

  return (
    <div className={`selector-pais ${modo}`} ref={raiz}>
      <button ref={boton} type="button" id={id} className="pais-boton" disabled={deshabilitado} aria-haspopup="listbox" aria-expanded={abierto}
              aria-label={actual ? `${etiqueta}: ${actual.nombre} ${actual.prefijo}` : etiqueta} onClick={() => setAbierto((a) => !a)}
              onKeyDown={(e) => { if (e.key === 'ArrowDown' && !abierto) { e.preventDefault(); setAbierto(true); } }}>
        {actual ? <><Bandera codigo={actual.codigo} /><span className="pais-texto">{modo === 'prefijo' ? actual.prefijo : actual.nombre}</span></>
                : <span className="pais-texto pais-vacio-boton">{placeholder}</span>}
        <span className="pais-flecha" aria-hidden="true" />
      </button>
      {abierto && (
        <div className="pais-panel">
          <input ref={campo} type="search" className="pais-buscar" role="combobox" aria-label={`Buscar: ${etiqueta}`} aria-expanded="true" aria-controls={idLista}
                 aria-autocomplete="list" aria-activedescendant={planas[activo] ? idOpcion(planas[activo]!) : undefined} placeholder="Buscar país o código"
                 autoComplete="off" value={consulta} onChange={(e) => { setConsulta(e.target.value); setActivo(0); }} onKeyDown={teclas} />
          <ul id={idLista} className="pais-lista" role="listbox" aria-label={etiqueta}>
            {grupos.map((g) => (
              <Fragment key={g.titulo || 'resultados'}>
                {g.titulo && <li role="presentation" className="pais-grupo">{g.titulo}</li>}
                {g.paises.map((p) => (
                  <li key={p.codigo} id={idOpcion(p)} role="option" aria-selected={p.codigo === valor}
                      className={`pais-opcion${planas[activo]?.codigo === p.codigo ? ' activa' : ''}${p.codigo === valor ? ' elegida' : ''}`}
                      onMouseMove={() => { const i = planas.findIndex((x) => x.codigo === p.codigo); if (i !== activo) setActivo(i); }} onClick={() => elegir(p)}>
                    <Bandera codigo={p.codigo} />
                    <span className="pais-nombre">{p.nombre}</span>
                    <span className="pais-prefijo">{p.prefijo}</span>
                  </li>
                ))}
              </Fragment>
            ))}
            {planas.length === 0 && <li role="presentation" className="pais-sin-resultados">No encontramos ese país.</li>}
          </ul>
        </div>
      )}
    </div>
  );
}
