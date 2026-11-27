import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';

import { publicAccountsApi, saasApi } from './runtime';
import { server } from '../test/server';

describe('legal api', () => {
  it('loads the public legal payload without auth', async () => {
    server.use(
      http.get('*/api/v1/public/legal/', () => HttpResponse.json({
        legal_name: 'AGENDA', tax_id: '', address: '', contact_email: '', phone: '',
        terms_version: '1.0', privacy_version: '1.0', cookie_version: '1.0',
        effective_date: '2026-11-27', updated_at: null, complete: false,
      })),
    );
    const data = await publicAccountsApi.legal();
    expect(data.terms_version).toBe('1.0');
    expect(data.complete).toBe(false);
  });

  it('reads and patches the saas legal profile', async () => {
    server.use(
      http.get('*/api/v1/saas/legal/', () => HttpResponse.json({
        legal_name: 'AGENDA', tax_id: '', address: '', contact_email: '', phone: '',
        updated_at: null,
      })),
      http.patch('*/api/v1/saas/legal/', async ({ request }) => {
        const body = await request.json() as { contact_email: string };
        return HttpResponse.json({
          legal_name: 'AGENDA', tax_id: '', address: '',
          contact_email: body.contact_email, phone: '', updated_at: '2026-11-27T10:00:00Z',
        });
      }),
    );
    const profile = await saasApi.getLegal();
    expect(profile.legal_name).toBe('AGENDA');
    const updated = await saasApi.updateLegal({ contact_email: 'legal@agenda.cl' });
    expect(updated.contact_email).toBe('legal@agenda.cl');
  });
});
