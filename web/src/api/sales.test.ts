import { describe, expect, test, vi } from 'vitest';

import type { ApiClient } from './client';
import { createSalesApi } from './sales';

describe('sales api', () => {
  test('registra una devolución vinculada a la venta y sus líneas', async () => {
    const post = vi.fn(async () => ({} as never));
    const client = { post } as unknown as ApiClient;
    const input = {
      reason: 'Producto sin abrir',
      lines: [{ sale_line: 'line-1', quantity: '1.000' }],
    };

    await createSalesApi(client).createReturn('sale-1', input);

    expect(post).toHaveBeenCalledWith('/api/v1/sales/sale-1/returns/', input);
  });
});
