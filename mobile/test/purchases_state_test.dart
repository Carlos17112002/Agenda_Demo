import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingApi extends ApiClient {
  _RecordingApi() : super(baseUrl: 'http://fake');

  final List<String> calls = [];
  final List<Object?> bodies = [];

  Map<String, dynamic> purchase({String status = 'partially_received'}) => {
        'id': 'po-1', 'number': 'OC-100', 'supplier_name': 'Distribuidora Sur',
        'warehouse_name': 'Central', 'status': status, 'status_display': 'Recibida parcialmente',
        'total': '5000.0000', 'paid_amount': '2000.00', 'balance_due': '3000.00',
        'payment_status': 'partial', 'payment_status_display': 'Abonada',
        'lines': [
          {'id': 'line-1', 'product_name': 'Shampoo', 'product_sku': 'SKU-1',
           'quantity': '5.000', 'received_quantity': '2.000', 'pending_quantity': '3.000',
           'unit_cost': '1000.0000'},
        ],
        'payments': <dynamic>[],
      };

  @override
  Future<List<Map<String, dynamic>>> getList(String path,
      {Map<String, String>? query}) async {
    calls.add('GET $path');
    if (path == '/api/v1/purchases/') return [purchase()];
    if (path == '/api/v1/inventory/suppliers/') {
      return [{'id': 'sup-1', 'name': 'Distribuidora Sur', 'active': true}];
    }
    return const [];
  }

  @override
  Future<Map<String, dynamic>> postMap(String path,
      {Object? body, bool authenticated = true}) async {
    calls.add('POST $path');
    bodies.add(body);
    return purchase(status: 'received');
  }
}

void main() {
  test('carga compras, proveedores y recibe lo pendiente', () async {
    final api = _RecordingApi();
    final state = AppState(api: api, store: await LocalStore.memory());
    await state.loadPurchasingData();
    expect(state.purchases.single.number, 'OC-100');
    expect(state.purchases.single.balanceDue, '3000.00');
    expect(state.suppliers.single.name, 'Distribuidora Sur');

    await state.receivePurchase('po-1', [
      {'line': 'line-1', 'quantity': '3'},
    ]);
    expect(api.calls, contains('POST /api/v1/purchases/po-1/receive/'));
    expect(api.bodies.first, {
      'lines': [{'line': 'line-1', 'quantity': '3'}],
    });
  });
}
