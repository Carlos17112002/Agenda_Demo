import 'package:agenda_mobile/core/app_config.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('la app apunta a la API publicada por defecto', () {
    expect(defaultApiBaseUrl, 'https://agenda-demo-api.onrender.com');
  });

  test('el cliente usa la URL por defecto al construirse', () {
    expect(ApiClient().baseUrl, defaultApiBaseUrl);
  });

  test('normalizeBaseUrl cae en la URL por defecto si viene vacía', () {
    expect(ApiClient.normalizeBaseUrl('  '), defaultApiBaseUrl);
  });
}
