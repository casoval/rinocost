import { describe, expect, it } from 'vitest';
import { seParecen } from './recursosParecidos';

describe('recursos parecidos', () => {
  it('reconoce tildes, plurales y erratas', () => {
    expect(seParecen('Arena común', 'arena comun')).toBe(true);
    expect(seParecen('Clavos', 'Clavo')).toBe(true);
    expect(seParecen('Alambre de amarre', 'Alambre de amare')).toBe(true);
  });
  it('no mezcla medidas ni materiales distintos', () => {
    expect(seParecen('Tubería PVC 2"', 'Tubería PVC 4"')).toBe(false);
    expect(seParecen('Arena fina', 'Grava')).toBe(false);
  });
});
