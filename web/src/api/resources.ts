import type { ApiClient } from './client';
import type { ISODateTime, Paginated, UUID } from './types';

/** Room or equipment of a branch; `quantity` units can be in use at the same time. */
export type Resource = {
  id: UUID;
  company: UUID;
  branch: UUID;
  branch_name: string;
  name: string;
  quantity: number;
  active: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type ResourceInput = {
  branch: UUID;
  name: string;
  quantity: number;
  active: boolean;
};

export function createResourcesApi(client: ApiClient) {
  return {
    listAll: async (): Promise<Resource[]> => {
      const results: Resource[] = [];
      for (let page = 1; ; page += 1) {
        const data = await client.get<Paginated<Resource>>('/api/v1/resources/', {
          page,
          ordering: 'name',
        });
        results.push(...data.results);
        if (!data.next) return results;
      }
    },

    create: (input: ResourceInput) => client.post<Resource>('/api/v1/resources/', input),

    update: (id: UUID, input: Partial<ResourceInput>) =>
      client.patch<Resource>(`/api/v1/resources/${id}/`, input),
  };
}

export type ResourcesApi = ReturnType<typeof createResourcesApi>;
