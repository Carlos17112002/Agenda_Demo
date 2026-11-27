import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/privacy_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap({String? acceptedAt}) => Bootstrap.fromJson({
  'user': {'email': 'owner@example.com'},
  'company': {'name': 'Estudio Aurora'},
  'membership': {'role': 'owner'},
  'permissions': <String>[],
  'features': <String, dynamic>{},
  'modules': <String, dynamic>{},
  'billing_state': 'usable',
  'branches': <dynamic>[],
  'sync_resources': <dynamic>[],
  'server_time': '2026-11-27T12:00:00Z',
  'legal': {
    'accepted': acceptedAt != null,
    'terms_version': '1.0',
    'privacy_version': '1.0',
    'accepted_at': acceptedAt,
    'links': {
      'terms': 'http://x/legal/terminos',
      'privacy': 'http://x/legal/privacidad',
      'cookies': 'http://x/legal/cookies',
      'refunds': 'http://x/legal/reembolsos',
    },
  },
});

void main() {
  testWidgets('muestra estado, enlaces y almacenamiento local', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap(acceptedAt: '2026-11-27T12:00:00Z');
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: const MaterialApp(home: PrivacyScreen()),
      ),
    );

    expect(find.text('Privacidad'), findsOneWidget);
    expect(find.textContaining('Aceptado el 27/11/2026'), findsOneWidget);
    expect(find.text('Términos de uso'), findsOneWidget);
    expect(find.text('Política de privacidad'), findsOneWidget);
    expect(find.text('Política de cookies'), findsOneWidget);
    expect(find.text('Reembolsos'), findsOneWidget);
    expect(
      find.textContaining('No usamos cookies de publicidad'),
      findsOneWidget,
    );
    expect(find.text('Revisar consentimiento'), findsOneWidget);
  });

  testWidgets('sin aceptación muestra estado pendiente', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: const MaterialApp(home: PrivacyScreen()),
      ),
    );

    expect(find.text('Pendiente de aceptación.'), findsOneWidget);
  });
}
