import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/purchases_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('muestra compras con saldo y estado de pago', (tester) async {
    final state = AppState(
      api: ApiClient(baseUrl: 'http://fake'),
      store: await LocalStore.memory(),
    );
    state.purchases = [
      PurchaseRecord({
        'id': 'po-1', 'number': 'OC-100', 'supplier_name': 'Distribuidora Sur',
        'warehouse_name': 'Central', 'status': 'partially_received',
        'status_display': 'Recibida parcialmente', 'total': '5000',
        'paid_amount': '2000', 'balance_due': '3000', 'payment_status': 'partial',
        'payment_status_display': 'Abonada', 'lines': <dynamic>[], 'payments': <dynamic>[],
      }),
    ];
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(theme: buildAgendaTheme(), home: const PurchasesScreen()),
      ),
    );
    expect(find.text('Compras'), findsWidgets);
    expect(find.text('OC-100'), findsOneWidget);
    expect(find.textContaining('3.000'), findsWidgets);
  });
}
