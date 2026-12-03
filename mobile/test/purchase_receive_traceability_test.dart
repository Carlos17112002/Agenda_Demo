import 'dart:convert';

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

class _RecordingApi extends ApiClient {
  _RecordingApi() : super(baseUrl: 'http://fake');

  final List<String> paths = [];
  final List<Map<String, dynamic>> bodies = [];

  @override
  Future<List<Map<String, dynamic>>> getList(String path,
      {Map<String, String>? query}) async {
    paths.add('GET $path');
    return const [];
  }

  @override
  Future<Map<String, dynamic>> postMap(String path,
      {Object? body, bool authenticated = true}) async {
    paths.add('POST $path');
    bodies.add(jsonDecode(jsonEncode(body)) as Map<String, dynamic>);
    return const {'id': 'ok'};
  }
}

Future<AppState> _stateWith(_RecordingApi api) async => AppState(
  api: api,
  store: await LocalStore.memory(),
);

Future<void> _pump(WidgetTester tester, AppState state, Widget child) async {
  tester.view.physicalSize = const Size(420, 1200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ChangeNotifierProvider.value(
      value: state,
      child: MaterialApp(
        theme: buildAgendaTheme(),
        home: Scaffold(body: child),
      ),
    ),
  );
}

void main() {
  testWidgets('recibir una compra con lotes y series manda su trazabilidad', (
    tester,
  ) async {
    final api = _RecordingApi();
    final state = await _stateWith(api);
    final purchase = PurchaseRecord({
      'id': 'po-1',
      'number': 'OC-100',
      'lines': [
        {
          'id': 'l1', 'product_name': 'Serum', 'product_sku': 'SR-1',
          'quantity': '3.000', 'received_quantity': '0.000', 'pending_quantity': '3.000',
          'unit_cost': '500.0000', 'lot_code': 'LOTE-9', 'expires_on': '2027-01-31',
          'track_batches': true,
        },
        {
          'id': 'l2', 'product_name': 'Secador', 'product_sku': 'SC-1',
          'quantity': '3.000', 'received_quantity': '0.000', 'pending_quantity': '3.000',
          'unit_cost': '1000.0000', 'track_serials': true,
        },
      ],
    });
    await _pump(tester, state, PurchaseReceiveSheet(purchase: purchase));
    await tester.pumpAndSettle();

    expect(find.text('Código de lote'), findsOneWidget);
    expect(find.text('Series (una por línea)'), findsOneWidget);

    await tester.enterText(
      find.widgetWithText(TextField, 'Código de lote'),
      'LOTE-7',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Vence (AAAA-MM-DD)'),
      '2027-05-31',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Series (una por línea)'),
      'SN-1\nSN-2\nSN-3',
    );
    await tester.ensureVisible(find.text('Registrar recepción'));
    await tester.tap(find.text('Registrar recepción'));
    await tester.pumpAndSettle();

    expect(api.paths, contains('POST /api/v1/purchases/po-1/receive/'));
    final lines = (api.bodies.single['lines'] as List).cast<Map<String, dynamic>>();
    expect(lines.first, {
      'line': 'l1', 'quantity': '3.000', 'lot_code': 'LOTE-7', 'expires_on': '2027-05-31',
    });
    expect(lines.last, {
      'line': 'l2', 'quantity': '3', 'serials': ['SN-1', 'SN-2', 'SN-3'],
    });
  });

  testWidgets('crear un traspaso de un producto seriado manda las series', (
    tester,
  ) async {
    final api = _RecordingApi();
    final state = await _stateWith(api);
    await _pump(
      tester,
      state,
      TransferCreateSheet(
        warehouses: [
          WarehouseRecord({'id': 'w1', 'name': 'Central'}),
          WarehouseRecord({'id': 'w2', 'name': 'Anexo'}),
        ],
        products: [
          ProductRecord({
            'id': 'p1', 'sku': 'SC-1', 'name': 'Secador', 'track_serials': true,
          }),
        ],
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.widgetWithText(DropdownButtonFormField<String>, 'Origen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Central').last);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(DropdownButtonFormField<String>, 'Destino'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Anexo').last);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(DropdownButtonFormField<String>, 'Producto'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('SC-1 · Secador').last);
    await tester.pumpAndSettle();

    expect(find.text('Series (una por línea)'), findsOneWidget);
    await tester.enterText(
      find.widgetWithText(TextField, 'Series (una por línea)'),
      'SN-1\nSN-2\nSN-3',
    );
    await tester.ensureVisible(find.text('Crear traspaso'));
    await tester.tap(find.text('Crear traspaso'));
    await tester.pumpAndSettle();

    expect(api.paths, contains('POST /api/v1/inventory/transfers/'));
    final lines = (api.bodies.single['lines'] as List).cast<Map<String, dynamic>>();
    expect(lines.single['serials'], ['SN-1', 'SN-2', 'SN-3']);
  });
}
