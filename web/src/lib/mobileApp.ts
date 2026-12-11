export const MOBILE_APP_URL =
  import.meta.env.VITE_MOBILE_APK_URL ??
  'https://github.com/Carlos17112002/Agenda_Demo/releases/latest/download/agenda-1.0.0.apk';

export const MOBILE_IOS_URL = import.meta.env.VITE_MOBILE_IOS_URL?.trim() || null;
