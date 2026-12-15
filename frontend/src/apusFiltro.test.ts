import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';

describe('edApusDe', () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it('manda la página pedida aunque el navegador no tenga URLSearchParams.size', async () => {
    vi.spyOn(URLSearchParams.prototype, 'size', 'get').mockReturnValue(undefined as never);
    const fetch = vi.fn().mockResolvedValue(new Response('[]', { headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('window', { dispatchEvent: () => true, setTimeout, clearTimeout });
    await api.edApusDe(1, undefined, { despues: 500, limite: 500 });
    expect(String(fetch.mock.calls[0][0])).toContain('?despues=500&limite=500');
  });
});
