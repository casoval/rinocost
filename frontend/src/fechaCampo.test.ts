import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  aISO, aTexto, aTextoLargo, desdeISO, deTexto, diaDeLaSemana, diasDelMes, enmascarar, enmascararHora, fueraDeRango, horaValida, limitar, semanasDelMes,
  sumarDias, sumarMeses,
} from './fechaCampo';

describe('escribir la fecha como día/mes/año', () => {
  it('pone las barras solas, sin dejar una colgando', () => {
    expect(enmascarar('')).toBe('');
    expect(enmascarar('1')).toBe('1');
    expect(enmascarar('15')).toBe('15');
    expect(enmascarar('150')).toBe('15/0');
    expect(enmascarar('1503')).toBe('15/03');
    expect(enmascarar('15031')).toBe('15/03/1');
    expect(enmascarar('15031990')).toBe('15/03/1990');
  });

  it('no deja pasar de 4 cifras en el año ni letras', () => {
    expect(enmascarar('150319901234')).toBe('15/03/1990');
    expect(enmascarar('15a03b1990')).toBe('15/03/1990');
    expect(enmascarar('abc')).toBe('');
  });

  it('acepta separadores y completa el cero («5/3/1990»)', () => {
    expect(enmascarar('5/3/1990')).toBe('05/03/1990');
    expect(enmascarar('5-3-1990')).toBe('05/03/1990');
    expect(enmascarar('5.3.1990')).toBe('05/03/1990');
    expect(enmascarar('5 3 1990')).toBe('05/03/1990');
    expect(enmascarar('15/')).toBe('15/');
    expect(enmascarar('/')).toBe('');
    expect(enmascarar('//')).toBe('');
  });

  it('borrar de a una letra funciona: la barra se puede quitar', () => {
    expect(enmascarar('15/03/199')).toBe('15/03/199');
    expect(enmascarar('15/03/')).toBe('15/03/');
    expect(enmascarar('15/03')).toBe('15/03');
    expect(enmascarar('15/0')).toBe('15/0');
    expect(enmascarar('15/')).toBe('15/');
    expect(enmascarar('15')).toBe('15');
  });

  it('una fecha pegada en formato AAAA-MM-DD se convierte', () => {
    expect(enmascarar('1990-03-15')).toBe('15/03/1990');
    expect(enmascarar(' 2026-12-13 ')).toBe('13/12/2026');
  });
});

describe('texto ↔ ISO', () => {
  it('lee fechas que existen', () => {
    expect(deTexto('15/03/1990')).toBe('1990-03-15');
    expect(deTexto('5/3/1990')).toBe('1990-03-05');
    expect(deTexto('29/02/2024')).toBe('2024-02-29');
    expect(deTexto('31/12/2026')).toBe('2026-12-31');
  });

  it('rechaza lo incompleto y lo que no existe', () => {
    for (const malo of ['', '15/03', '15/03/19', '29/02/2023', '31/04/2020', '00/01/2020', '15/13/2020', '32/01/2020', '15/03/0999', 'aa/bb/cccc'])
      expect(deTexto(malo), malo).toBeNull();
  });

  it('muestra siempre día/mes/año', () => {
    expect(aTexto('1990-03-15')).toBe('15/03/1990');
    expect(aTexto('2026-01-05')).toBe('05/01/2026');
    expect(aTexto('')).toBe('');
    expect(aTexto(null)).toBe('');
    expect(aTexto('1990-02-31')).toBe('');
    expect(aTextoLargo('2026-12-13')).toBe('13 de diciembre de 2026');
  });

  it('ida y vuelta', () => {
    for (const iso of ['1990-03-15', '2024-02-29', '2000-12-31', '1900-01-01']) expect(deTexto(aTexto(iso))).toBe(iso);
  });
});

describe('cálculos de calendario', () => {
  it('meses con 28, 29, 30 y 31 días', () => {
    expect(diasDelMes(2023, 2)).toBe(28);
    expect(diasDelMes(2024, 2)).toBe(29);
    expect(diasDelMes(1900, 2)).toBe(28);   // 1900 no fue bisiesto
    expect(diasDelMes(2000, 2)).toBe(29);
    expect(diasDelMes(2026, 4)).toBe(30);
    expect(diasDelMes(2026, 12)).toBe(31);
  });

  it('suma días cruzando mes y año', () => {
    expect(sumarDias('2026-12-31', 1)).toBe('2027-01-01');
    expect(sumarDias('2026-03-01', -1)).toBe('2026-02-28');
    expect(sumarDias('2024-03-01', -1)).toBe('2024-02-29');
    expect(sumarDias('2026-12-13', 7)).toBe('2026-12-20');
    expect(sumarDias('2026-12-13', -365)).toBe('2025-12-13');
  });

  it('suma meses y conserva el último día si el mes es más corto', () => {
    expect(sumarMeses('2026-01-31', 1)).toBe('2026-02-28');
    expect(sumarMeses('2024-01-31', 1)).toBe('2024-02-29');
    expect(sumarMeses('2026-12-15', 1)).toBe('2027-01-15');
    expect(sumarMeses('2026-01-15', -1)).toBe('2025-12-15');
    expect(sumarMeses('2026-03-15', 12)).toBe('2027-03-15');
    expect(sumarMeses('2026-03-15', -15)).toBe('2024-12-15');
  });

  it('la semana empieza el lunes', () => {
    expect(diaDeLaSemana('2026-12-14')).toBe(0);   // lunes
    expect(diaDeLaSemana('2026-12-13')).toBe(6);   // domingo
    expect(diaDeLaSemana('2026-12-01')).toBe(1);   // martes
  });

  it('el calendario de diciembre de 2026 tiene 6 semanas y empieza el lunes 30 de noviembre', () => {
    const s = semanasDelMes(2026, 12);
    expect(s).toHaveLength(6);
    expect(s.every((f) => f.length === 7)).toBe(true);
    expect(s[0]![0]).toBe('2026-11-30');
    expect(s[0]![1]).toBe('2026-12-01');
    expect(s[4]![3]).toBe('2026-12-31');
    expect(s[5]![6]).toBe('2027-01-10');
  });

  it('un mes que empieza lunes no arrastra días del mes anterior', () => {
    expect(semanasDelMes(2026, 6)[0]![0]).toBe('2026-06-01');   // 1.º de junio de 2026 fue lunes
  });

  it('desdeISO / aISO', () => {
    expect(desdeISO('2026-12-13')).toEqual({ a: 2026, m: 12, d: 13 });
    expect(desdeISO('2026-13-01')).toBeNull();
    expect(desdeISO('26-12-13')).toBeNull();
    expect(aISO(990, 1, 2)).toBe('0990-01-02');
  });
});

describe('límites', () => {
  it('detecta lo anterior al mínimo y lo posterior al máximo', () => {
    expect(fueraDeRango('2000-01-01', '2001-01-01', '2010-01-01')).toBe('antes');
    expect(fueraDeRango('2011-01-01', '2001-01-01', '2010-01-01')).toBe('despues');
    expect(fueraDeRango('2005-01-01', '2001-01-01', '2010-01-01')).toBeNull();
    expect(fueraDeRango('2010-01-01', '2001-01-01', '2010-01-01')).toBeNull();   // el límite mismo vale
    expect(fueraDeRango('1800-01-01')).toBeNull();
  });

  it('acota', () => {
    expect(limitar('2020-01-01', '2021-01-01', '2022-01-01')).toBe('2021-01-01');
    expect(limitar('2030-01-01', '2021-01-01', '2022-01-01')).toBe('2022-01-01');
    expect(limitar('2021-06-01', '2021-01-01', '2022-01-01')).toBe('2021-06-01');
  });
});

describe('hora de 24 horas', () => {
  it('pone los dos puntos solos', () => {
    expect(enmascararHora('')).toBe('');
    expect(enmascararHora('1')).toBe('1');
    expect(enmascararHora('14')).toBe('14');
    expect(enmascararHora('143')).toBe('14:3');
    expect(enmascararHora('1430')).toBe('14:30');
    expect(enmascararHora('14:30')).toBe('14:30');
    expect(enmascararHora('143099')).toBe('14:30');
  });

  it('valida', () => {
    for (const ok of ['00:00', '09:05', '23:59', '12:30']) expect(horaValida(ok)).toBe(true);
    for (const mal of ['', '24:00', '12:60', '1:30', '12:5', '12-30', 'ab:cd']) expect(horaValida(mal), mal).toBe(false);
  });
});

describe('ningún campo de fecha depende del idioma del navegador', () => {
  /** Todos los .tsx de src (menos las pruebas). */
  function archivos(dir: string): string[] {
    return readdirSync(dir).flatMap((n) => {
      const ruta = join(dir, n);
      return statSync(ruta).isDirectory() ? archivos(ruta) : /\.tsx$/.test(n) && !/\.test\.tsx$/.test(n) ? [ruta] : [];
    });
  }

  it('no queda ningún <input type="date">, "datetime-local" ni "time": se usa CampoFecha / CampoFechaHora (día/mes/año y 24 horas)', () => {
    const sinComentarios = (t: string) => t.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '');
    const malos = archivos(resolve(__dirname)).filter((f) => /type=["'](date|datetime-local|time|month|week)["']/.test(sinComentarios(readFileSync(f, 'utf8'))));
    expect(malos.map((f) => f.replace(resolve(__dirname), 'src'))).toEqual([]);
  });
});
