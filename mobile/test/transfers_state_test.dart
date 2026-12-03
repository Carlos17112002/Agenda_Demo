import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingApi extends ApiClient {
  _RecordingApi() : super(baseUrl: 'http://fake');

  final List<String> calls = [];
  final List<Object?> bodies = [];

  Map<String, dynamic> transfer({String status = 'dispatched'}) => {
        'id': 'tr-1', 'number': 'TR-100', 'from_warehouse_name': 'Central',
        'to_warehouse_name': 'Anexo', 'status': status, 'status_display': 'Despachada',
        'lines': [
          {'id': 'tl-1', 'product_name': 'Shampoo', 'product_sku': 'SKU-1',
           'quantity': '4.000', 'received_quantity': '0.000', 'unit_cost': '0.0000',
           'serials': <dynamic>[]},
        ],
      };

  @override
  Future<List<Map<String, dynamic>>> getList(String path,
      {Map<String, String>? query}) async {
    calls.add('GET $path');
    if (path == '/api/v1/inventory/transfers/') return [transfer()];
    return const [];
  }

  @override
  Future<Map<String, dynamic>> postMap(String path,
      {Object? body, bool authenticated = true}) async {
    calls.add('POST $path');
    bodies.add(body);
    return transfer(status: 'received');
  }
}

void main() {
  test('recorre etapas y registra la diferencia con motivo', () async {
    final api = _RecordingApi();
    final state = AppState(api: api, store: await LocalStore.memory());
    await state.loadPurchasingData();
    expect(state.transfers.single.toWarehouseName, 'Anexo');

    await state.transferAction('tr-1', 'dispatch');
    expect(api.calls, contains('POST /api/v1/inventory/transfers/tr-1/dispatch/'));

    await state.receiveTransfer('tr-1', lines: [
      {'line': 'tl-1', 'received_quantity': '3'},
    ], reason: 'Faltó una caja');
    expect(api.bodies.last, {
      'lines': [{'line': 'tl-1', 'received_quantity': '3'}],
      'reason': 'Faltó una caja',
    });
  });
}
