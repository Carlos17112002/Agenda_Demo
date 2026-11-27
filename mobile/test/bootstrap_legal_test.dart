import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _bootstrap({Map<String, dynamic>? legal}) => {
  'user': {'email': 'persona@example.com'},
  'company': {'id': 'c1', 'name': 'Demo'},
  'membership': {'role': 'owner'},
  'permissions': <String>[],
  'features': <String, dynamic>{},
  'modules': <String, dynamic>{},
  'billing_state': 'legacy',
  'subscription': null,
  'branches': <dynamic>[],
  'sync_resources': <dynamic>[],
  'server_time': '',
  'companies': <dynamic>[],
  'legal': ?legal,
};

class _LegalApi extends ApiClient {
  _LegalApi() : super(baseUrl: 'http://fake');

  final List<String> posted = [];
  Map<String, dynamic> nextBootstrap = _bootstrap();
  ApiException? failure;

  @override
  Future<Map<String, dynamic>> getMap(
    String path, {
    Map<String, String>? query,
  }) async {
    return nextBootstrap;
  }

  @override
  Future<Map<String, dynamic>> postMap(
    String path, {
    Object? body,
    bool authenticated = true,
  }) async {
    posted.add(path);
    final error = failure;
    if (error != null) throw error;
    return const {};
  }
}

void main() {
  test('lee el estado legal del bootstrap', () {
    final bootstrap = Bootstrap.fromJson(
      _bootstrap(
        legal: {
          'accepted': true,
          'terms_version': '2.0',
          'privacy_version': '2.1',
          'links': {'terms': '/legal/terminos', 'privacy': '/legal/privacidad'},
        },
      ),
    );

    expect(bootstrap.legalAccepted, isTrue);
    expect(bootstrap.legalTermsVersion, '2.0');
    expect(bootstrap.legalPrivacyVersion, '2.1');
    expect(bootstrap.legalLinks['privacy'], '/legal/privacidad');
  });

  test('usa valores por defecto cuando falta el bloque legal', () {
    final bootstrap = Bootstrap.fromJson(_bootstrap());

    expect(bootstrap.legalAccepted, isFalse);
    expect(bootstrap.legalTermsVersion, '1.0');
    expect(bootstrap.legalPrivacyVersion, '1.0');
    expect(bootstrap.legalLinks, isEmpty);
  });

  test('acceptLegal registra la aceptación y recarga el bootstrap', () async {
    final api = _LegalApi()
      ..nextBootstrap = _bootstrap(
        legal: {'accepted': false, 'terms_version': '1.0'},
      );
    final state = AppState(api: api, store: await LocalStore.memory());

    final ok = await state.acceptLegal();

    expect(ok, isTrue);
    expect(api.posted, ['/api/v1/legal/accept/']);
    expect(state.bootstrap, isNotNull);
  });

  test('acceptLegal devuelve false y expone el error de la API', () async {
    final api = _LegalApi()
      ..failure = ApiException(400, 'No se pudo registrar la aceptación.');
    final state = AppState(api: api, store: await LocalStore.memory());

    final ok = await state.acceptLegal();

    expect(ok, isFalse);
    expect(state.errorMessage, 'No se pudo registrar la aceptación.');
  });
}
