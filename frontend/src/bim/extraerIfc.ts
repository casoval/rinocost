/**
 * Extractor de elementos y cantidades de un IFC, en el navegador (web-ifc). Es el equivalente del lector de Python
 * (backend/app/importers/ifc_parser.py) y DEBE dar lo mismo: lo comprueba extraerIfc.test.ts contra los resultados que
 * genera Python para los mismos archivos (src/bim/__fixtures__).
 *
 * Qué hace y qué NO hace (igual que Python):
 *  - Lee las cantidades que el IFC ya declara (IfcElementQuantity). NO calcula nada desde la geometría ni inventa lo que falta.
 *  - NO convierte a SI: manda el valor CRUDO y el factor a SI. La conversión (con Decimal) y los avisos los hace el servidor.
 *  - Excluye huecos (IfcOpeningElement) y elementos virtuales.
 *
 * No toca el DOM ni el Worker: recibe un IfcAPI ya inicializado, así corre igual en el navegador, en un worker y en las pruebas.
 */
import * as WebIFC from 'web-ifc';
import type { IfcAPI } from 'web-ifc';

export type TipoCantidad = 'longitud' | 'area' | 'volumen' | 'peso' | 'conteo';

export interface CantidadCruda {
  conjunto: string;
  nombre: string;
  tipo: TipoCantidad;
  /** Valor tal como está en el IFC (sin convertir). */
  valor: number;
  /** Factor para llevarlo a SI (m, m², m³, kg). El servidor multiplica con Decimal. */
  factor: number;
}

export interface ElementoCrudo {
  global_id: string;
  clase: string;
  nombre: string | null;
  tipo: string | null;
  nivel: string | null;
  materiales: string[];
  cantidades: CantidadCruda[];
}

export interface Cabecera {
  esquema: string;
  unidad_longitud: string;
}

export interface Extraccion {
  /** Identificador del modelo dentro de web-ifc (el visor 3D lo usa para pedir la geometría sin abrir el archivo otra vez). */
  modeloId: number;
  cabecera: Cabecera;
  /** Elementos que se van a extraer (ya sin huecos ni virtuales). */
  total: number;
  /** Recorre los elementos de a uno (el llamador los agrupa en lotes). */
  elementos(): Generator<ElementoCrudo>;
  /** Igual, pero con el número de línea (expressID) de cada elemento: es la clave con la que web-ifc entrega la geometría. */
  elementosConId(): Generator<{ id: number; elemento: ElementoCrudo }>;
  /** Cantidades que traían su propia unidad (solo informativo para el aviso). Válido tras recorrer los elementos. */
  unidadesPropias(): number;
  /** Cantidades que no se pudieron mandar (valor no finito o fuera de rango, factor inválido). Tras recorrer los elementos. */
  descartadas(): number;
  cerrar(): void;
}

// --- límites que el servidor valida (backend/app/api/bim.py); se recorta aquí para que un dato raro no tumbe todo el lote ---
const MAX_TEXTO = 255;
const MAX_NIVEL = 120;
const MAX_CANT_TEXTO = 120;
const MAX_VALOR = 1e15;
const MAX_FACTOR = 1e9;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Linea = any; // web-ifc devuelve objetos sin tipar

const PREFIJO_EXP: Record<string, number> = {
  EXA: 18, PETA: 15, TERA: 12, GIGA: 9, MEGA: 6, KILO: 3, HECTO: 2, DECA: 1,
  DECI: -1, CENTI: -2, MILLI: -3, MICRO: -6, NANO: -9, PICO: -12, FEMTO: -15, ATTO: -18,
};
// Unidades que son una potencia pura de la longitud: el prefijo se eleva a ese exponente (dm³ = 1e-3 m³, no 0,1 m³).
const EXP_LONGITUD: Record<string, number> = { METRE: 1, SQUARE_METRE: 2, CUBIC_METRE: 3 };

const CANTIDADES: Record<number, { campo: string; tipo: TipoCantidad; unidad: string | null }> = {
  [WebIFC.IFCQUANTITYLENGTH]: { campo: 'LengthValue', tipo: 'longitud', unidad: 'LENGTHUNIT' },
  [WebIFC.IFCQUANTITYAREA]: { campo: 'AreaValue', tipo: 'area', unidad: 'AREAUNIT' },
  [WebIFC.IFCQUANTITYVOLUME]: { campo: 'VolumeValue', tipo: 'volumen', unidad: 'VOLUMEUNIT' },
  [WebIFC.IFCQUANTITYWEIGHT]: { campo: 'WeightValue', tipo: 'peso', unidad: 'MASSUNIT' },
  [WebIFC.IFCQUANTITYCOUNT]: { campo: 'CountValue', tipo: 'conteo', unidad: null },
};
const EXCLUIDAS = new Set<number>([WebIFC.IFCOPENINGELEMENT, WebIFC.IFCOPENINGSTANDARDCASE, WebIFC.IFCVIRTUALELEMENT]);

const aArray = (v: { size(): number; get(i: number): number }): number[] => {
  const salida: number[] = new Array(v.size());
  for (let i = 0; i < salida.length; i++) salida[i] = v.get(i);
  return salida;
};
const potencia10 = (e: number) => Number(`1e${e}`); // exacto, a diferencia de 0.001 ** 3
/** Texto de un atributo IfcLabel/IfcText; vacío = null (igual que el `or None` de Python). */
const texto = (x: Linea): string | null => (typeof x?.value === 'string' && x.value !== '' ? x.value : null);
/** Número de una medida de web-ifc: viene como { _representationValue } (las referencias sin resolver traen { value }). */
const numero = (x: Linea): number => (typeof x?._representationValue === 'number' ? x._representationValue : typeof x?.value === 'number' ? x.value : NaN);
const refs = (x: Linea): number[] => (Array.isArray(x) ? x.map((r) => r?.value).filter((v): v is number => typeof v === 'number') : []);
const ref = (x: Linea): number | null => (typeof x?.value === 'number' ? x.value : null);

/** Escala de una unidad a la unidad base de IfcOpenShell (metro, m², m³; para la masa, el GRAMO). */
function escalaUnidad(unidad: Linea): number {
  let escala = 1;
  let u = unidad;
  for (let i = 0; i < 10 && u && u.type === WebIFC.IFCCONVERSIONBASEDUNIT; i++) {
    escala *= numero(u.ConversionFactor?.ValueComponent);
    u = u.ConversionFactor?.UnitComponent;
  }
  if (u && u.type === WebIFC.IFCSIUNIT) {
    const prefijo: string | undefined = u.Prefix?.value;
    const nombre = String(u.Name?.value ?? '').replace('METER', 'METRE');
    const e10 = prefijo ? PREFIJO_EXP[prefijo] ?? 0 : 0;
    const expLong = EXP_LONGITUD[nombre];
    escala *= potencia10(expLong ? e10 * expLong : e10);
  }
  return escala;
}

interface Escalas {
  LENGTHUNIT: number;
  AREAUNIT: number;
  VOLUMEUNIT: number;
  MASSUNIT: number;
  nombreLongitud: string;
}

/** Misma lógica que _escalas_proyecto de Python: área/volumen no declarados se derivan de la longitud; la masa va en kg. */
function escalasProyecto(api: IfcAPI, m: number): Escalas {
  const ids = aArray(api.GetLineIDsWithType(m, WebIFC.IFCPROJECT));
  const unidades: Linea[] = ids.length ? api.GetLine(m, ids[0], true)?.UnitsInContext?.Units ?? [] : [];
  const declaradas = new Set<string>(unidades.map((u) => u?.UnitType?.value).filter(Boolean));
  const buscar = (tipo: string) => unidades.find((u) => u?.UnitType?.value === tipo);
  const escala = (tipo: string) => {
    const u = buscar(tipo);
    return u ? escalaUnidad(u) : 1;
  };
  const L = escala('LENGTHUNIT');
  const ul = buscar('LENGTHUNIT');
  const nombreLongitud = !ul
    ? 'METRE'
    : ul.type === WebIFC.IFCSIUNIT
      ? `${ul.Prefix?.value ?? ''}${String(ul.Name?.value ?? 'METRE').toUpperCase()}`
      : String(ul.Name?.value ?? 'METRE').toUpperCase();
  return {
    LENGTHUNIT: L,
    AREAUNIT: declaradas.has('AREAUNIT') ? escala('AREAUNIT') : L ** 2,
    VOLUMEUNIT: declaradas.has('VOLUMEUNIT') ? escala('VOLUMEUNIT') : L ** 3,
    // IfcOpenShell da la masa respecto al gramo; la app guarda kg. Sin unidad de masa declarada se asume kg.
    MASSUNIT: declaradas.has('MASSUNIT') ? escala('MASSUNIT') / 1000 : 1,
    nombreLongitud,
  };
}

export const MENSAJE_NO_ES_IFC = 'No se pudo leer el archivo como IFC. Revisa que sea un archivo .ifc válido y que no esté dañado.';

export interface OpcionesApertura {
  /** Ajustes de web-ifc (p. ej. COORDINATE_TO_ORIGIN para el visor). */
  settings?: WebIFC.LoaderSettings;
  /** false = no leer las cantidades (el visor 3D no las necesita: las lee del servidor). Por defecto true. */
  conCantidades?: boolean;
}

export function abrirIfc(api: IfcAPI, datos: Uint8Array, opciones: OpcionesApertura = {}): Extraccion {
  let m: number;
  try {
    m = api.OpenModel(datos, opciones.settings);
  } catch {
    // web-ifc falla con errores internos poco claros ante un archivo que no es IFC.
    throw new Error(MENSAJE_NO_ES_IFC);
  }
  if (m < 0) throw new Error(MENSAJE_NO_ES_IFC);
  try {
    return construir(api, m, opciones.conCantidades ?? true);
  } catch (e) {
    api.CloseModel(m);
    throw new Error(`${MENSAJE_NO_ES_IFC} (detalle técnico: ${e instanceof Error ? e.message : String(e)})`);
  }
}

function construir(api: IfcAPI, m: number, conCantidades: boolean): Extraccion {
  const ids = (tipo: number, heredados = false) => aArray(api.GetLineIDsWithType(m, tipo, heredados));
  const esc = escalasProyecto(api, m);

  // --- Un solo recorrido por cada tipo de relación (mucho más rápido que consultar elemento por elemento) ---
  const qtoDe = new Map<number, number[]>(); // elemento -> conjuntos de cantidades (IfcElementQuantity)
  for (const relId of conCantidades ? ids(WebIFC.IFCRELDEFINESBYPROPERTIES) : []) {
    const rel = api.GetLine(m, relId, false);
    const def = ref(rel.RelatingPropertyDefinition);
    if (def === null || api.GetLineType(m, def) !== WebIFC.IFCELEMENTQUANTITY) continue;
    for (const o of refs(rel.RelatedObjects)) (qtoDe.get(o) ?? qtoDe.set(o, []).get(o)!).push(def);
  }
  const tipoDe = new Map<number, number>();
  for (const relId of ids(WebIFC.IFCRELDEFINESBYTYPE)) {
    const rel = api.GetLine(m, relId, false);
    const t = ref(rel.RelatingType);
    if (t !== null) for (const o of refs(rel.RelatedObjects)) if (!tipoDe.has(o)) tipoDe.set(o, t);
  }
  const contenedorDe = new Map<number, number>();
  for (const relId of ids(WebIFC.IFCRELCONTAINEDINSPATIALSTRUCTURE)) {
    const rel = api.GetLine(m, relId, false);
    const c = ref(rel.RelatingStructure);
    if (c !== null) for (const e of refs(rel.RelatedElements)) if (!contenedorDe.has(e)) contenedorDe.set(e, c);
  }
  const agregadoDe = new Map<number, number>(); // solo IfcRelAggregates: así sube un contenedor hasta el piso
  const padreDe = new Map<number, number>(); // agregados y anidados: así hereda un elemento sin contenedor propio
  for (const [tipoRel, soloAgregado] of [[WebIFC.IFCRELAGGREGATES, true], [WebIFC.IFCRELNESTS, false]] as const) {
    for (const relId of ids(tipoRel)) {
      const rel = api.GetLine(m, relId, false);
      const padre = ref(rel.RelatingObject);
      if (padre === null) continue;
      for (const h of refs(rel.RelatedObjects)) {
        if (soloAgregado && !agregadoDe.has(h)) agregadoDe.set(h, padre);
        if (!padreDe.has(h)) padreDe.set(h, padre);
      }
    }
  }
  const materialDe = new Map<number, number>(); // objeto (o tipo) -> su material (la primera asociación gana)
  for (const relId of ids(WebIFC.IFCRELASSOCIATESMATERIAL)) {
    const rel = api.GetLine(m, relId, false);
    const mat = ref(rel.RelatingMaterial);
    if (mat !== null) for (const o of refs(rel.RelatedObjects)) if (!materialDe.has(o)) materialDe.set(o, mat);
  }

  // --- Resolutores con caché (muchos elementos comparten tipo, nivel y material) ---
  const esPiso = (id: number) => api.GetLineType(m, id) === WebIFC.IFCBUILDINGSTOREY;
  /** Igual que ifcopenshell.util.element.get_container: con `soloPiso` sube por agregados hasta un IfcBuildingStorey. */
  const contenedor = (id: number, soloPiso: boolean, profundidad = 0): number | null => {
    if (profundidad > 50) return null; // modelo mal formado con ciclos
    const c = contenedorDe.get(id);
    if (c !== undefined) {
      if (!soloPiso) return c;
      let x: number | undefined = c;
      for (let i = 0; x !== undefined && i < 50; i++) {
        if (esPiso(x)) return x;
        x = agregadoDe.get(x);
      }
      return null;
    }
    const p = padreDe.get(id);
    return p !== undefined ? contenedor(p, soloPiso, profundidad + 1) : null;
  };
  const cacheNivel = new Map<number, string | null>();
  const nivelDe = (id: number): string | null => {
    const c = contenedor(id, true) ?? contenedor(id, false);
    if (c === null) return null;
    if (!cacheNivel.has(c)) {
      const l = api.GetLine(m, c, false);
      cacheNivel.set(c, texto(l.Name) ?? texto(l.LongName));
    }
    return cacheNivel.get(c)!;
  };
  const cacheTipo = new Map<number, string | null>();
  const nombreTipo = (id: number): string | null => {
    if (!cacheTipo.has(id)) cacheTipo.set(id, texto(api.GetLine(m, id, false).Name));
    return cacheTipo.get(id)!;
  };
  const cacheMaterial = new Map<number, string[]>();
  const nombresMaterial = (matId: number): string[] => {
    const hit = cacheMaterial.get(matId);
    if (hit) return hit;
    let x: Linea = api.GetLine(m, matId, true);
    if (x?.type === WebIFC.IFCMATERIALLAYERSETUSAGE) x = x.ForLayerSet;
    else if (x?.type === WebIFC.IFCMATERIALPROFILESETUSAGE) x = x.ForProfileSet;
    let materiales: Linea[] = [];
    switch (x?.type) {
      case WebIFC.IFCMATERIAL: materiales = [x]; break;
      case WebIFC.IFCMATERIALLAYERSET: materiales = (x.MaterialLayers ?? []).map((l: Linea) => l?.Material); break;
      case WebIFC.IFCMATERIALPROFILESET: materiales = (x.MaterialProfiles ?? []).map((p: Linea) => p?.Material); break;
      case WebIFC.IFCMATERIALCONSTITUENTSET: materiales = (x.MaterialConstituents ?? []).map((c: Linea) => c?.Material); break;
      case WebIFC.IFCMATERIALLIST: materiales = x.Materials ?? []; break;
      default: materiales = []; // otro tipo de asociación: sin nombres (Python también lo deja vacío)
    }
    const nombres: string[] = [];
    for (const mat of materiales) {
      const n = texto(mat?.Name);
      if (n && !nombres.includes(n)) nombres.push(n);
    }
    cacheMaterial.set(matId, nombres);
    return nombres;
  };

  const elementosIds = ids(WebIFC.IFCELEMENT, true).filter((id) => !EXCLUIDAS.has(api.GetLineType(m, id)));
  let unidadPropia = 0;
  let descartadas = 0;

  function cantidadesDe(id: number): CantidadCruda[] {
    const salida: CantidadCruda[] = [];
    for (const qtoId of qtoDe.get(id) ?? []) {
      const qto = api.GetLine(m, qtoId, true);
      const conjunto = (texto(qto.Name) ?? '(sin nombre)').slice(0, MAX_CANT_TEXTO);
      for (const q of qto.Quantities ?? []) {
        const def = CANTIDADES[q?.type];
        if (!def) continue; // IfcQuantityTime, IfcPhysicalComplexQuantity…: no son cómputo de obra
        const valor = numero(q[def.campo]);
        if (q[def.campo] == null) continue;
        let factor = 1;
        if (def.unidad !== null) {
          if (q.Unit) {
            unidadPropia++;
            factor = escalaUnidad(q.Unit) / (def.tipo === 'peso' ? 1000 : 1);
          } else {
            factor = esc[def.unidad as 'LENGTHUNIT' | 'AREAUNIT' | 'VOLUMEUNIT' | 'MASSUNIT'];
          }
        }
        if (!Number.isFinite(valor) || Math.abs(valor) > MAX_VALOR || !Number.isFinite(factor) || factor <= 0 || factor > MAX_FACTOR) {
          descartadas++; // el servidor rechazaría todo el lote por una sola cantidad inválida
          continue;
        }
        salida.push({ conjunto, nombre: (texto(q.Name) ?? '(sin nombre)').slice(0, MAX_CANT_TEXTO), tipo: def.tipo, valor, factor });
      }
    }
    return salida;
  }

  function* elementosConId(): Generator<{ id: number; elemento: ElementoCrudo }> {
    for (const id of elementosIds) {
      const l = api.GetLine(m, id, false);
      const tipoId = tipoDe.get(id);
      const nombreDelTipo = tipoId !== undefined ? nombreTipo(tipoId) : null;
      // Material propio del elemento; si no tiene, el de su tipo (igual que get_materials con herencia).
      const matId = materialDe.get(id) ?? (tipoId !== undefined ? materialDe.get(tipoId) : undefined);
      yield { id, elemento: {
        global_id: String(l.GlobalId?.value ?? ''),
        clase: api.GetNameFromTypeCode(api.GetLineType(m, id)),
        nombre: texto(l.Name)?.slice(0, MAX_TEXTO) ?? null,
        tipo: (nombreDelTipo ?? texto(l.ObjectType))?.slice(0, MAX_TEXTO) ?? null,
        nivel: nivelDe(id)?.slice(0, MAX_NIVEL) ?? null,
        materiales: (matId !== undefined ? nombresMaterial(matId) : []).map((n) => n.slice(0, MAX_TEXTO)),
        cantidades: conCantidades ? cantidadesDe(id) : [],
      } };
    }
  }
  function* elementos(): Generator<ElementoCrudo> {
    for (const x of elementosConId()) yield x.elemento;
  }

  return {
    modeloId: m,
    cabecera: { esquema: api.GetModelSchema(m).slice(0, 20), unidad_longitud: esc.nombreLongitud.slice(0, 20) },
    total: elementosIds.length,
    elementos,
    elementosConId,
    unidadesPropias: () => unidadPropia,
    descartadas: () => descartadas,
    cerrar: () => api.CloseModel(m),
  };
}

/** Agrupa cualquier secuencia en lotes de `tamano` (el último puede ser más corto). */
export function* enLotes<T>(origen: Iterable<T>, tamano: number): Generator<T[]> {
  if (!(tamano >= 1)) throw new Error('El tamaño del lote debe ser al menos 1.');
  let lote: T[] = [];
  for (const x of origen) {
    lote.push(x);
    if (lote.length === tamano) {
      yield lote;
      lote = [];
    }
  }
  if (lote.length) yield lote;
}
