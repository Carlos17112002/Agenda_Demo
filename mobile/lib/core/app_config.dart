/// Servidor que trae la app de fábrica. Se puede cambiar al compilar con
/// `--dart-define=AGENDA_API_URL=https://otro-servidor`.
const String defaultApiBaseUrl = String.fromEnvironment(
  'AGENDA_API_URL',
  defaultValue: 'https://agenda-demo-api.onrender.com',
);
