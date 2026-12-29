/** Absolute address of the company's public booking page. */
export function bookingPageLink(bookingUrl: string): string {
  // Without a public domain the API returns a path relative to itself.
  const base = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';
  return new URL(bookingUrl, base).toString();
}

/** Public page where the customer confirms the booking with one tap. */
export function confirmLink(bookingUrl: string, publicCode: string): string {
  const page = new URL(
    `reserva/${encodeURIComponent(publicCode)}/`,
    bookingPageLink(bookingUrl),
  );
  page.searchParams.set('confirmar', '1');
  return page.toString();
}
