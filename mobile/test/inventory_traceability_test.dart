import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/inventory_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('la sección de lotes muestra vencidos y por vencer', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: buildAgendaTheme(),
        home: Scaffold(
          body: BatchSection(
            expiring: [
              BatchRecord({
                'lot_code': 'L-30',
                'product_name': 'Tinte',
                'quantity': '2',
                'expiry_status': 'expiring',
                'expires_on': '2026-12-20',
              }),
            ],
            expired: [
              BatchRecord({
                'lot_code': 'L-VIEJO',
                'product_name': 'Tinte',
                'quantity': '1',
                'expiry_status': 'expired',
                'expires_on': '2026-11-01',
              }),
            ],
            onSearch: () {},
          ),
        ),
      ),
    );

    expect(find.text('Lotes'), findsOneWidget);
    expect(find.text('L-30'), findsOneWidget);
    expect(find.text('L-VIEJO'), findsOneWidget);
    expect(find.text('Buscar serie'), findsOneWidget);
  });

  testWidgets('el movimiento de un producto con lote envía lote y vencimiento', (
    tester,
  ) async {
    Map<String, dynamic>? payload;
    final product = ProductRecord({
      'id': 'p1',
      'name': 'Tinte',
      'sku': 'T-1',
      'track_batches': true,
    });
    await tester.pumpWidget(
      MaterialApp(
        theme: buildAgendaTheme(),
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                payload = await showModalBottomSheet<Map<String, dynamic>>(
                  context: context,
                  isScrollControlled: true,
                  builder: (_) => MovementSheet(
                    products: [product],
                    warehouses: [
                      WarehouseRecord({'id': 'w1', 'name': 'Central'}),
                    ],
                    variantsFor: (_) => const [],
                  ),
                );
              },
              child: const Text('Abrir'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Abrir'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
    await tester.enterText(
      find.widgetWithText(TextField, 'Código de lote'),
      'L-77',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Vence (AAAA-MM-DD)'),
      '2027-03-31',
    );
    await tester.ensureVisible(find.text('Guardar movimiento'));
    await tester.tap(find.text('Guardar movimiento'));
    await tester.pumpAndSettle();

    expect(payload?['lot_code'], 'L-77');
    expect(payload?['expires_on'], '2027-03-31');
  });

  testWidgets('el movimiento de un producto con series exige una por unidad', (
    tester,
  ) async {
    Map<String, dynamic>? payload;
    final product = ProductRecord({
      'id': 'p1',
      'name': 'Tinte',
      'sku': 'T-1',
      'track_serials': true,
    });
    await tester.pumpWidget(
      MaterialApp(
        theme: buildAgendaTheme(),
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                payload = await showModalBottomSheet<Map<String, dynamic>>(
                  context: context,
                  isScrollControlled: true,
                  builder: (_) => MovementSheet(
                    products: [product],
                    warehouses: [
                      WarehouseRecord({'id': 'w1', 'name': 'Central'}),
                    ],
                    variantsFor: (_) => const [],
                  ),
                );
              },
              child: const Text('Abrir'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Abrir'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
    await tester.enterText(
      find.widgetWithText(TextField, 'Series (una por línea)'),
      'SN-1\nSN-2',
    );
    await tester.ensureVisible(find.text('Guardar movimiento'));
    await tester.tap(find.text('Guardar movimiento'));
    await tester.pumpAndSettle();

    expect(payload?['serials'], ['SN-1', 'SN-2']);
  });
}
