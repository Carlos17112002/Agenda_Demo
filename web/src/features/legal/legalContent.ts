export type LegalKind = 'terminos' | 'privacidad' | 'cookies' | 'reembolsos';

export type LegalSection = {
  heading: string;
  paragraphs: string[];
  table?: Array<[string, string, string, string]>;
};

export type LegalDoc = {
  slug: LegalKind;
  title: string;
  intro: string;
  versionKey: 'terms_version' | 'privacy_version' | 'cookie_version';
  sections: LegalSection[];
};

export const LEGAL_DOCS: Record<LegalKind, LegalDoc> = {
  terminos: {
    slug: 'terminos',
    title: 'Términos de uso',
    intro: 'Estas condiciones regulan el uso de AGENDA como plataforma de agenda y reservas.',
    versionKey: 'terms_version',
    sections: [
      {
        heading: 'Quiénes somos',
        paragraphs: [
          'AGENDA es una plataforma chilena para gestionar agenda, reservas, clientes, equipo, inventario y ventas de pequeños y medianos negocios. Al crear una cuenta o usar el servicio aceptas estos términos.',
        ],
      },
      {
        heading: 'Tu cuenta',
        paragraphs: [
          'Debes entregar información veraz y mantener la confidencialidad de tus credenciales. Eres responsable de la actividad realizada con tu cuenta y debes avisarnos al correo de contacto publicado en esta página ante cualquier uso no autorizado.',
        ],
      },
      {
        heading: 'Uso aceptable',
        paragraphs: [
          'No puedes usar AGENDA para actividades ilícitas, para enviar comunicaciones no solicitadas, para intentar acceder a datos de otras empresas ni para interferir con el funcionamiento del servicio.',
        ],
      },
      {
        heading: 'Planes y pagos',
        paragraphs: [
          'Los precios vigentes se publican en /precios en pesos chilenos (CLP). El cobro es procesado por Mercado Pago; AGENDA no almacena datos de tarjetas.',
          'La suscripción se renueva automáticamente según el período contratado y puedes cancelarla en cualquier momento desde Facturación.',
        ],
      },
      {
        heading: 'Prueba y disponibilidad',
        paragraphs: [
          'Los planes pueden incluir un período de prueba según lo indicado en /precios. Buscamos mantener el servicio disponible de forma continua, aunque puede haber mantenciones programadas o interrupciones por causas ajenas a AGENDA.',
        ],
      },
      {
        heading: 'Datos de tus clientes',
        paragraphs: [
          'La empresa que contrata AGENDA es responsable de los datos personales de sus clientes. AGENDA actúa como encargado del tratamiento y solo los usa para prestar el servicio, según se describe en la Política de privacidad.',
        ],
      },
      {
        heading: 'Propiedad intelectual',
        paragraphs: [
          'El software, la marca y los contenidos de AGENDA pertenecen a sus titulares. Conservas la propiedad de la información que ingresas y nos autorizas a tratarla para operar el servicio.',
        ],
      },
      {
        heading: 'Suspensión y término',
        paragraphs: [
          'Podemos suspender cuentas con pagos pendientes, con uso que vulnere estos términos o que afecte a otros usuarios. Puedes cerrar tu cuenta desde la consola de facturación; los datos se conservan según la Política de privacidad.',
        ],
      },
      {
        heading: 'Cambios',
        paragraphs: [
          'Podemos actualizar estos términos. Publicaremos la nueva versión con su fecha de vigencia en esta página y, si el cambio es relevante, te avisaremos por correo.',
        ],
      },
      {
        heading: 'Ley aplicable',
        paragraphs: [
          'Estos términos se rigen por la ley chilena. Cualquier controversia se someterá a los tribunales competentes de Chile, sin perjuicio de los derechos que la Ley 19.496 reconoce a los consumidores.',
        ],
      },
    ],
  },
  privacidad: {
    slug: 'privacidad',
    title: 'Política de privacidad',
    intro: 'Explicamos qué datos tratamos, para qué los usamos y cómo puedes ejercer tus derechos.',
    versionKey: 'privacy_version',
    sections: [
      {
        heading: 'Responsable',
        paragraphs: [
          'El responsable del tratamiento es la entidad indicada en el bloque de identidad de esta página. Para ejercer tus derechos o resolver dudas escríbenos al correo de contacto.',
        ],
      },
      {
        heading: 'Datos que tratamos',
        paragraphs: [
          'Tratamos datos de identificación y contacto de usuarios (nombre, correo, teléfono), datos de la empresa y sus sucursales, información de clientes y reservas que la empresa ingresa, y datos técnicos de uso como dirección IP y registros de acceso.',
        ],
      },
      {
        heading: 'Para qué usamos tus datos',
        paragraphs: [
          'Usamos los datos para prestar el servicio de agenda y reservas, autenticar usuarios, enviar correos operativos como confirmaciones, recordatorios y verificación, procesar pagos de la suscripción, entregar soporte y mantener la seguridad de la plataforma.',
        ],
      },
      {
        heading: 'Base de licitud',
        paragraphs: [
          'Tratamos datos para ejecutar el contrato contigo, para cumplir obligaciones legales, para proteger intereses legítimos de seguridad y, cuando corresponde, con tu consentimiento, como ocurre con las cookies de preferencias.',
        ],
      },
      {
        heading: 'Encargados y transferencias',
        paragraphs: [
          'Usamos proveedores que tratan datos por cuenta nuestra: Mercado Pago para pagos, Render para alojamiento y un proveedor de correo transaccional para los envíos. Algunos pueden almacenar información fuera de Chile con garantías contractuales de protección.',
        ],
      },
      {
        heading: 'Cuánto tiempo conservamos',
        paragraphs: [
          'Conservamos los datos mientras la cuenta esté activa y hasta 90 días después del cierre, salvo la información de facturación, que se conserva 6 años por obligaciones tributarias.',
        ],
      },
      {
        heading: 'Tus derechos',
        paragraphs: [
          'Puedes solicitar acceso, rectificación, cancelación, oposición y portabilidad de tus datos escribiendo al correo de contacto. Responderemos dentro de los plazos legales.',
        ],
      },
      {
        heading: 'Seguridad',
        paragraphs: [
          'Aplicamos medidas técnicas y organizativas como cifrado en tránsito, control de acceso por empresa y registro de actividades. Ningún sistema es infalible; te pedimos usar contraseñas robustas y mantenerlas privadas.',
        ],
      },
      {
        heading: 'Cookies',
        paragraphs: [
          'Usamos cookies y almacenamiento local necesarios para la sesión y, si aceptas, para recordar preferencias como el tema. Puedes cambiar tu elección en cualquier momento desde Preferencias de cookies.',
        ],
      },
      {
        heading: 'Si eres cliente de una empresa que usa AGENDA',
        paragraphs: [
          'Si reservaste un servicio en un negocio que usa AGENDA, la empresa es responsable de tus datos y puedes dirigirte a ella para ejercer tus derechos. Nosotros tratamos esa información solo por su cuenta.',
        ],
      },
      {
        heading: 'Menores de edad',
        paragraphs: [
          'El servicio está dirigido a mayores de 18 años. No recopilamos conscientemente datos de menores; si detectas un caso, escríbenos para eliminarlos.',
        ],
      },
      {
        heading: 'Cambios',
        paragraphs: [
          'Publicaremos cualquier cambio en esta página con su fecha de vigencia. Si afecta tus derechos de forma relevante, te avisaremos por correo.',
        ],
      },
    ],
  },
  cookies: {
    slug: 'cookies',
    title: 'Política de cookies',
    intro: 'Usamos solo lo necesario para la sesión y, si aceptas, para recordar tus preferencias.',
    versionKey: 'cookie_version',
    sections: [
      {
        heading: 'Qué son',
        paragraphs: [
          'Las cookies y el almacenamiento local son pequeños registros que el navegador guarda para que el sitio funcione y recuerde tus elecciones.',
        ],
      },
      {
        heading: 'Qué categorías usamos',
        paragraphs: [
          'Usamos solo dos categorías: necesarias, que permiten iniciar sesión y proteger la cuenta, y preferencias, que recuerdan ajustes como el tema. No usamos cookies publicitarias ni de seguimiento.',
        ],
      },
      {
        heading: 'Cookies y almacenamiento que usamos',
        paragraphs: [],
        table: [
          ['agenda.web.refresh', 'Necesaria', 'sessionStorage', 'Renueva la sesión'],
          ['agenda.web.session', 'Necesaria', 'localStorage', 'Sesión y empresa activa'],
          ['agenda.consent.v1', 'Necesaria', 'localStorage', 'Preferencias de cookies'],
          ['agenda.web.theme', 'Preferencias', 'sessionStorage', 'Tema elegido'],
          ['agenda.booking.notice.v1', 'Necesaria', 'localStorage', 'Aviso de cookies de reserva'],
        ],
      },
      {
        heading: 'Cómo cambiar tus preferencias',
        paragraphs: [
          'Puedes aceptar todas, usar solo las necesarias o elegir preferencias desde el aviso de cookies. El enlace Preferencias de cookies del pie te permite cambiarlo cuando quieras.',
        ],
      },
      {
        heading: 'Duración',
        paragraphs: [
          'Las entradas de sesión duran hasta que cierras el navegador o la sesión. Las de almacenamiento local permanecen hasta que las borras o cambias tu elección.',
        ],
      },
      {
        heading: 'Contacto',
        paragraphs: [
          'Si tienes dudas sobre cookies, escríbenos al correo de contacto publicado en esta página.',
        ],
      },
    ],
  },
  reembolsos: {
    slug: 'reembolsos',
    title: 'Política de reembolsos',
    intro: 'Cuándo procede un reembolso de la suscripción y cómo solicitarlo.',
    versionKey: 'terms_version',
    sections: [
      {
        heading: 'Alcance',
        paragraphs: [
          'Esta política explica cuándo procede un reembolso de la suscripción de AGENDA. Aplica a los cobros procesados por Mercado Pago a nombre de la empresa contratante.',
        ],
      },
      {
        heading: 'Sin reembolso por uso voluntario',
        paragraphs: [
          'No reembolsamos períodos ya iniciados por decisión del cliente. Puedes cancelar en cualquier momento desde Facturación para evitar la siguiente renovación; mantendrás el acceso hasta el final del período pagado.',
        ],
      },
      {
        heading: 'Errores de cobro',
        paragraphs: [
          'Reembolsamos cobros duplicados, montos incorrectos y cobros realizados después de una cancelación confirmada. En esos casos devolvemos el monto por el mismo medio de pago.',
        ],
      },
      {
        heading: 'Cómo solicitarlo',
        paragraphs: [
          'Escríbenos al correo de contacto indicando el nombre de la empresa, RUT, fecha del cobro y comprobante. Responderemos en un máximo de 10 días hábiles y coordinaremos la devolución con Mercado Pago.',
        ],
      },
      {
        heading: 'Derechos del consumidor',
        paragraphs: [
          'Nada en esta política limita los derechos que la Ley 19.496 sobre protección de los derechos de los consumidores reconoce a las personas.',
        ],
      },
      {
        heading: 'Contacto',
        paragraphs: [
          'Para dudas sobre cobros o reembolsos usa el correo de contacto publicado en esta página.',
        ],
      },
    ],
  },
};
