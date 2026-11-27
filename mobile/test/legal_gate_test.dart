import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:agenda_mobile/app.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap({bool legalAccepted = false, bool payment = false}) =>
    Bootstrap.fromJson({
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
      'billing': {'requires_payment_method': payment},
      'legal': {
        'accepted': legalAccepted,
        'terms_version': '1.0',
        'privacy_version': '1.0',
        'accepted_at': null,
        'links': {'terms': 'http://x/legal/terminos'},
      },
    });

void main() {
  testWidgets('muestra el consentimiento legal antes de la app', (
    tester,
  ) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    app.status = AppStatus.ready;

    await tester.pumpWidget(AgendaApp(state: app));

    expect(find.text('Antes de continuar'), findsOneWidget);
    expect(find.text('Aceptar y continuar'), findsOneWidget);
  });

  testWidgets('la aceptación requiere marcar la casilla', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    app.status = AppStatus.ready;

    await tester.pumpWidget(AgendaApp(state: app));

    final button = tester.widget<FilledButton>(find.byType(FilledButton));
    expect(button.onPressed, isNull);

    await tester.tap(find.byType(Checkbox));
    await tester.pump();

    final enabled = tester.widget<FilledButton>(find.byType(FilledButton));
    expect(enabled.onPressed, isNotNull);
  });

  testWidgets('el cambio de clave y el cobro tienen prioridad', (
    tester,
  ) async {
    final app = AppState();
    app.bootstrap = _bootstrap(payment: true);
    app.status = AppStatus.ready;

    await tester.pumpWidget(AgendaApp(state: app));

    expect(find.text('Antes de continuar'), findsNothing);
  });
}
