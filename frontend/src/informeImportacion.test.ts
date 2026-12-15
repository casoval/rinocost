import { describe, expect, it } from 'vitest';
import { lineasDeAlertas, resumenDeAlertas } from './informeImportacion';
import type { AlertaFilaOut } from './types';

const alerta = (nivel: AlertaFilaOut['nivel'], codigo: string, fila: number | null, mensaje: string): AlertaFilaOut => ({ nivel, codigo, fila, mensaje });

describe('informe de importación', () => {
  const alertas = [
    alerta('advertencia', 'apu_repetido', 938, "El APU 'H >2 m' ya apareció en la fila 935. Se importan ambos."),
    alerta('info', 'apu_sin_unidad', 5, 'Sin unidad.'),
    alerta('error', 'tipo_desconocido', 12, 'tipo no reconocido'),
    alerta('advertencia', 'apu_repetido', 9230, 'Repetido B'),
  ];

  it('muestra todas las líneas, sin recortar, con los errores primero', () => {
    const l = lineasDeAlertas(alertas);
    expect(l).toHaveLength(4);
    expect(l[0]).toBe('[Error] Fila 12: tipo no reconocido');
    expect(l[1]).toContain('Fila 938');
    expect(l[3]).toBe('[Nota] Fila 5: Sin unidad.');
  });

  it('no pierde nada con cientos de avisos', () => {
    const muchas = Array.from({ length: 803 }, (_, i) => alerta('advertencia', 'apu_repetido', i + 2, `aviso ${i}`));
    expect(lineasDeAlertas(muchas)).toHaveLength(803);
    expect(resumenDeAlertas(muchas)).toBe('803 aviso(s).');
  });

  it('el resumen cuenta por nivel y por tipo', () => {
    expect(resumenDeAlertas(alertas)).toBe('1 error(es) · 2 aviso(s) · 1 nota(s). Por tipo: apu_repetido ×2 · apu_sin_unidad ×1 · tipo_desconocido ×1.');
  });
});
