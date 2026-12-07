import { isRouteErrorResponse, useRouteError } from 'react-router-dom';

import { StatusPage, type StatusPageKind } from '../components/ui/StatusPage';

function responseDetail(data: unknown): string | undefined {
  if (!data || typeof data !== 'object' || !('detail' in data)) return undefined;
  return typeof data.detail === 'string' ? data.detail : undefined;
}

export function RouteErrorPage() {
  const error = useRouteError();
  const status = isRouteErrorResponse(error) ? error.status : 500;
  const detail = isRouteErrorResponse(error) ? responseDetail(error.data) : undefined;
  const normalizedDetail = detail?.toLocaleLowerCase();

  let kind: StatusPageKind = 'error';
  if (status === 404) kind = 'not-found';
  if (status === 403) kind = 'forbidden';
  if (status === 402) {
    kind = normalizedDetail?.includes('límite') ? 'limit-reached' : 'payment-required';
  }

  return (
    <StatusPage
      kind={kind}
      statusCode={status}
      description={
        kind === 'payment-required' || kind === 'limit-reached' ? detail : undefined
      }
      onRetry={kind === 'error' ? () => window.location.reload() : undefined}
    />
  );
}
