/**
 * Nombres de las cantidades que traen los IFC (Qto_*BaseQuantities) en español. Solo es presentación: lo que se guarda y se
 * compara es siempre el nombre original del archivo (aparece como ayuda al pasar el mouse), que es la trazabilidad con el modelo.
 */
const NOMBRES: Record<string, string> = {
  Length: 'Longitud', Width: 'Ancho', Height: 'Altura', Depth: 'Profundidad', Thickness: 'Espesor', Perimeter: 'Perímetro',
  Area: 'Área', GrossArea: 'Área bruta', NetArea: 'Área neta',
  GrossFootprintArea: 'Área en planta bruta', NetFootprintArea: 'Área en planta neta',
  GrossSideArea: 'Área lateral bruta', NetSideArea: 'Área lateral neta',
  GrossSurfaceArea: 'Superficie bruta', NetSurfaceArea: 'Superficie neta', OuterSurfaceArea: 'Superficie exterior',
  CrossSectionArea: 'Área de sección',
  Volume: 'Volumen', GrossVolume: 'Volumen bruto', NetVolume: 'Volumen neto',
  Weight: 'Peso', GrossWeight: 'Peso bruto', NetWeight: 'Peso neto',
  Count: 'Cantidad',
};

const UNIDADES: Record<string, string> = { m: 'm', m2: 'm²', m3: 'm³', kg: 'kg', u: 'u' };

/** «NetSideArea» → «Área lateral neta». Si no se conoce, se deja tal cual. */
export const nombreCantidad = (nombre: string): string => NOMBRES[nombre] ?? nombre;

/** «m2» → «m²». */
export const textoUnidad = (unidad: string): string => UNIDADES[unidad] ?? unidad;

const formatoNumero = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });
/** 1234.5 m2 → «1.234,5 m²» (según la configuración regional de Bolivia). */
export const textoCantidad = (valor: number, unidad: string): string => `${formatoNumero.format(valor)} ${textoUnidad(unidad)}`;
