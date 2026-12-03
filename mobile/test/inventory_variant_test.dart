import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/inventory_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('el movimiento incluye la variante elegida', (tester) async {
    Map<String, dynamic>? payload;
    final product = ProductRecord({'id': 'p1', 'name': 'Tinte', 'sku': 'T-1'});
    final variant = ProductVariantRecord({
      'id': 'v1', 'product': 'p1', 'name': 'Rubio / M', 'sku': 'T-1-RM',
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
                    variantsFor: (_) => [variant],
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
    await tester.tap(find.text('Sin variante').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Rubio / M').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
    await tester.ensureVisible(find.text('Guardar movimiento'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Guardar movimiento'));
    await tester.pumpAndSettle();

    expect(payload?['variant'], 'v1');
    expect(payload?['quantity'], '2.000');
  });
}
