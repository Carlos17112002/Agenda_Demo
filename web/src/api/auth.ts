import type { AuthGateway } from '../auth/AuthProvider';
import type { ApiClient } from './client';
import type {
  Bootstrap,
  CompanySummary,
  LoginResponse,
  PasswordChangeResponse,
  RefreshResponse,
  TenantContextResponse,
  User,
} from './types';

export function createAuthGateway(client: ApiClient): AuthGateway {
  return {
    // Sin auth: un 401 aquí no debe disparar otra renovación. La de refresh se
    // esperaría a sí misma y dejaría el panel cargando para siempre.
    login: (email, password) =>
      client.request<LoginResponse>('/api/v1/auth/token/', {
        method: 'POST',
        body: { email, password },
        auth: false,
      }),
    refresh: (refresh) =>
      client.request<RefreshResponse>('/api/v1/auth/token/refresh/', {
        method: 'POST',
        body: { refresh },
        auth: false,
      }),
    companies: () => client.get<CompanySummary[]>('/api/v1/companies/mine/?include=all'),
    createContext: (companyId) =>
      client.post<TenantContextResponse>('/api/v1/tenant-contexts/', { company: companyId }),
    bootstrap: () => client.get<Bootstrap>('/api/v1/mobile/bootstrap/'),
    logout: (refresh) => client.post<void>('/api/v1/auth/logout/', { refresh }),
    me: () => client.get<User>('/api/v1/auth/me/'),
    changePassword: (current, next) =>
      client.post<PasswordChangeResponse>('/api/v1/auth/password/change/', {
        current_password: current,
        new_password: next,
      }),
  };
}
