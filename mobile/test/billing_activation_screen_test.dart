import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/billing_activation_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap() => Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner'},
      'permissions': ['subscription.read', 'subscription.manage'],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': true,
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
        'next_charge_at': '2026-12-11T12:00:00Z',
      },
    });

void main() {
  testWidgets('muestra plan y botón de registro', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: const MaterialApp(home: BillingActivationScreen()),
      ),
    );
    expect(find.text('Activa el cobro de tu plan'), findsOneWidget);
    expect(find.text('Pro'), findsOneWidget);
    expect(find.textContaining('Primer cobro'), findsOneWidget);
    expect(find.text('Registrar método de pago'), findsOneWidget);
    expect(find.text('Cerrar sesión'), findsOneWidget);
  });
}
