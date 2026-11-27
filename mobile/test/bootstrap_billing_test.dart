import 'package:flutter_test/flutter_test.dart';

import 'package:agenda_mobile/data/models.dart';

void main() {
  test('Bootstrap interpreta el bloque de cobro', () {
    final bootstrap = Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio'},
      'membership': {'role': 'owner'},
      'permissions': <String>[],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': true,
        'card_last4': null,
        'next_charge_at': '2026-12-11T12:00:00Z',
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
      },
    });

    expect(bootstrap.requiresPaymentMethod, isTrue);
    expect(bootstrap.cardLast4, isNull);
    expect(bootstrap.billingPlanName, 'Pro');
    expect(bootstrap.billingAmount, '19990.00');
    expect(bootstrap.toJson()['billing'], isA<Map<String, dynamic>>());
  });
}
