import { formatTime } from './dates';

const CHILE = '56';

/** Digits WhatsApp expects (country code included), or null if the phone is unusable. */
export function whatsappNumber(phone: string): string | null {
  const trimmed = phone.trim();
  let digits = trimmed.replace(/\D/g, '');
  const international = trimmed.startsWith('+') || digits.startsWith('00');
  digits = digits.replace(/^0+/, '');
  // Local numbers in Chile have nine digits and are usually saved without the prefix.
  if (!international && digits.length === 9) digits = `${CHILE}${digits}`;
  if (digits.length < (international ? 8 : 11) || digits.length > 15) return null;
  // A Chilean number is always the prefix plus nine digits.
  if (digits.startsWith(CHILE) && digits.length !== 11) return null;
  return digits;
}

/** Opens the chat with the text ready; the person still has to press send. */
export function whatsappLink(phone: string, message: string): string | null {
  const number = whatsappNumber(phone);
  return number ? `https://wa.me/${number}?text=${encodeURIComponent(message)}` : null;
}

export function bookingMessage({
  customerName,
  companyName,
  serviceName,
  branchName,
  startAt,
  timezone,
  confirmUrl,
}: {
  customerName: string;
  companyName: string;
  serviceName: string;
  branchName: string;
  startAt: string;
  timezone: string;
  confirmUrl: string;
}): string {
  const day = new Intl.DateTimeFormat('es-CL', {
    timeZone: timezone,
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  }).format(new Date(startAt));
  const lines = [
    `Hola ${customerName}, te recordamos tu cita en ${companyName}:`,
    `${serviceName}, ${day} a las ${formatTime(startAt, timezone)}, en ${branchName}.`,
  ];
  if (confirmUrl) lines.push(`Confirma tu asistencia aquí: ${confirmUrl}`);
  return lines.join('\n');
}

export function fillWinBackMessage(template: string, firstName: string): string {
  return template.replace(/\{nombre\}/gi, () => firstName);
}
