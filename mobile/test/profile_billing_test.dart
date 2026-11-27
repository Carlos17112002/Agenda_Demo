import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/profile_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

void main() {
  testWidgets('muestra próximo cobro y tarjeta registrada', (tester) async {
    tester.view.physicalSize = const Size(900, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final app = AppState(api: ApiClient(baseUrl: 'http://fake'))
      ..status = AppStatus.ready;
    app.bootstrap = Bootstrap.fromJson({
      'user': {'email': 'owner@example.com', 'first_name': 'Carlos'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner', 'role_display': 'Propietario'},
      'permissions': ['subscription.read', 'subscription.manage'],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'subscription': {
        'plan': {'name': 'Pro'},
        'effective_status': 'active',
        'days_remaining': 20,
      },
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': false,
        'card_last4': '4242',
        'next_charge_at': '2026-12-11T12:00:00Z',
        'subscription_status': 'active',
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
      },
    });
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: MaterialApp(
          theme: buildAgendaTheme(),
          home: const ProfileScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Tarjeta terminada en 4242'), findsOneWidget);
    expect(find.textContaining('Próximo cobro'), findsOneWidget);
  });
}
