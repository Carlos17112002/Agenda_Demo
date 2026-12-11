import type { ApiClient } from './client';

export type ImportResource = 'customers' | 'services' | 'workers' | 'branches';

export type ImportResult = {
  valid: boolean;
  resource?: ImportResource;
  row_count: number;
  created: number;
  preview?: Array<{ row: number; values: Record<string, string> }>;
  errors: Array<{ row: number; messages: string[] }>;
};

export function createImportsApi(client: ApiClient) {
  return {
    preview(resource: ImportResource, file: File) {
      const data = new FormData();
      data.append('file', file);
      return client.postForm<ImportResult>(`/api/v1/imports/${resource}/?preview=true`, data);
    },
    import(resource: ImportResource, file: File) {
      const data = new FormData();
      data.append('file', file);
      return client.postForm<ImportResult>(`/api/v1/imports/${resource}/`, data);
    },
  };
}
