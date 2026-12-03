import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/purchases_screen.dart';
import 'package:agenda_mobile/screens/transfers_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

Future<AppState> _state() async => AppState(
  api: ApiClient(baseUrl: 'http://fake'),
  store: await LocalStore.memory(),
);

void _phoneSurface(WidgetTester tester) {
  tester.view.physicalSize = const Size(320, 850);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

void main() {
  testWidgets('la línea de compra cabe en un teléfono estrecho', (
    tester,
  ) async {
    _phoneSurface(tester);
    final state = await _state();
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(
          theme: buildAgendaTheme(),
          home: Scaffold(
            body: PurchaseCreateSheet(
              suppliers: [
                SupplierRecord({'id': 's1', 'name': 'Distribuidora Sur'}),
              ],
              warehouses: [
                WarehouseRecord({'id': 'w1', 'name': 'Central'}),
              ],
              products: [
                ProductRecord({
                  'id': 'p1',
                  'sku': 'TINTE-001',
                  'name': 'Tinte permanente negro azabache extra fuerte',
                }),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
  });

  testWidgets('la línea de traspaso cabe en un teléfono estrecho', (
    tester,
  ) async {
    _phoneSurface(tester);
    final state = await _state();
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(
          theme: buildAgendaTheme(),
          home: Scaffold(
            body: TransferCreateSheet(
              warehouses: [
                WarehouseRecord({'id': 'w1', 'name': 'Central'}),
                WarehouseRecord({'id': 'w2', 'name': 'Norte'}),
              ],
              products: [
                ProductRecord({
                  'id': 'p1',
                  'sku': 'SECADOR-DEMO',
                  'name': 'Secador iónico profesional de cerámica',
                }),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
  });
}
