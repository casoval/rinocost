import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { ConfiguracionIaAdmin, ModeloIaAdmin, NivelModelo } from '../../tiposIa';
import { EstadoIa } from './EstadoIa';
import { ejemploCobro, faltaParaActivar, resumenIa } from './iaAdminEstado';

const config = (c: Partial<ConfiguracionIaAdmin> = {}): ConfiguracionIaAdmin => ({
  ia_activa: true, tipo_cambio_bob_usd: 6.96, margen: 2, bs_por_credito: 1, tope_solicitud_creditos: 50, tope_dia_creditos: 200, bono_bienvenida_creditos: 5,
  llamada_activa: false, llamada_modelo: 'gemini-3.8-live', llamada_voz: 'Charon', llamada_usd_minuto: 0.03, llamada_max_minutos: 5, ...c,
});
const modelo = (nivel: NivelModelo, activo: boolean): ModeloIaAdmin => ({ nivel, proveedor: 'gemini', modelo_id: 'x-modelo', precio_entrada_usd: 1, precio_salida_usd: 2, activo, nota: null });
const todos = (activos: NivelModelo[]) => (['rapido', 'estandar', 'experto'] as NivelModelo[]).map((n) => modelo(n, activos.includes(n)));

describe('faltaParaActivar', () => {
  it('rechaza el modelo sin definir o vacío', () => {
    expect(faltaParaActivar('(definir)', 1, 2)).toMatch(/identificador/);
    expect(faltaParaActivar('  ', 1, 2)).toMatch(/identificador/);
  });
  it('rechaza precio 0 en ambos lados, pero acepta que solo uno sea 0', () => {
    expect(faltaParaActivar('gemini-3.8-flash', 0, 0)).toMatch(/precio/);
    expect(faltaParaActivar('gemini-3.8-flash', 0, 2.5)).toBeNull();
  });
  it('avisa cuando un precio no es un número', () => {
    expect(faltaParaActivar('gemini-3.8-flash', NaN, 2)).toMatch(/número/);
  });
  it('acepta un modelo y precios completos', () => {
    expect(faltaParaActivar('gemini-3.5-flash-lite', 0.3, 2.5)).toBeNull();
  });
});

describe('resumenIa', () => {
  it('está lista con la IA encendida y el nivel Rápido activo', () => {
    const r = resumenIa(config(), todos(['rapido', 'estandar']));
    expect(r.lista).toBe(true);
    expect(r.titulo).toBe('La IA está funcionando');
    expect(r.detalle).toContain('Rápido, Medio');
    expect(r.detalle).not.toContain('Experto');
  });
  it('no está lista si falta el nivel Rápido, y lo dice', () => {
    const r = resumenIa(config(), todos(['estandar']));
    expect(r.lista).toBe(false);
    expect(r.detalle).toContain('Falta activar el nivel Rápido.');
  });
  it('no está lista con la IA apagada aunque haya niveles activos', () => {
    const r = resumenIa(config({ ia_activa: false }), todos(['rapido']));
    expect(r.lista).toBe(false);
    expect(r.detalle).toContain('Falta encender la IA.');
  });
  it('si falta todo, lista cada pendiente', () => {
    const r = resumenIa(config({ ia_activa: false }), todos([]));
    expect(r.detalle).toBe('Falta activar el nivel Rápido y encender la IA.');
  });
  it('Medio, Experto y llamadas son opcionales: no bloquean', () => {
    const r = resumenIa(config(), todos(['rapido']));
    expect(r.lista).toBe(true);
    expect(r.pasos.filter((p) => p.estado === 'opcional').map((p) => p.clave)).toEqual(['estandar', 'experto', 'llamadas']);
  });
  it('refleja las llamadas de voz cuando están permitidas', () => {
    const r = resumenIa(config({ llamada_activa: true }), todos(['rapido']));
    expect(r.pasos.find((p) => p.clave === 'llamadas')?.estado).toBe('ok');
  });
});

describe('ejemploCobro', () => {
  it('aplica la fórmula: dólares × cambio × margen ÷ Bs por crédito', () => {
    const e = ejemploCobro(0.01, 6.96, 2, 1);
    expect(e?.creditos).toBeCloseTo(0.1392, 6);
    expect(e?.bs).toBeCloseTo(0.1392, 6);
  });
  it('con 2 Bs por crédito cobra la mitad de créditos por el mismo importe', () => {
    const e = ejemploCobro(0.01, 6.96, 2, 2);
    expect(e?.creditos).toBeCloseTo(0.0696, 6);
    expect(e?.bs).toBeCloseTo(0.1392, 6);
  });
  it('devuelve null con números inválidos o con 0 Bs por crédito', () => {
    expect(ejemploCobro(0.01, NaN, 2, 1)).toBeNull();
    expect(ejemploCobro(0.01, 6.96, 2, 0)).toBeNull();
  });
});

describe('EstadoIa', () => {
  const html = (c: ConfiguracionIaAdmin, activos: NivelModelo[]) =>
    renderToStaticMarkup(<EstadoIa resumen={resumenIa(c, todos(activos))} encendida={c.ia_activa} ocupado={false} onAlternar={() => undefined} />);
  it('con la IA funcionando ofrece apagarla y marca los pasos cumplidos', () => {
    const h = html(config(), ['rapido']);
    expect(h).toContain('La IA está funcionando');
    expect(h).toContain('Apagar la IA');
    expect(h).toContain('class="panel ia-estado lista"');
  });
  it('si no está lista ofrece encenderla y explica qué falta', () => {
    const h = html(config({ ia_activa: false }), []);
    expect(h).toContain('La IA todavía no está lista');
    expect(h).toContain('Encender la IA');
    expect(h).toContain('Activa el nivel Rápido');
    expect(h).toContain('class="panel ia-estado pendiente"');
  });
  it('no muestra nombres de modelos de Gemini a nadie: solo los niveles', () => {
    expect(html(config(), ['rapido', 'estandar', 'experto'])).not.toContain('x-modelo');
  });
});
