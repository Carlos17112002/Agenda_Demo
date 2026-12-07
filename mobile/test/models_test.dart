import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _CacheAppState extends AppState {
  _CacheAppState(this.data);

  final Map<String, List<Map<String, dynamic>>> data;

  @override
  List<Map<String, dynamic>> cached(String resource) =>
      data[resource] ?? const [];
}

String _dateIn(int days) {
  final date = DateTime.now().add(Duration(days: days));
  final month = date.month.toString().padLeft(2, '0');
  final day = date.day.toString().padLeft(2, '0');
  return '${date.year}-$month-$day';
}

Map<String, dynamic> _bootstrapJson() => {
  'server_time': '2026-11-11T12:00:00Z',
  'user': {
    'id': 'u1',
    'email': 'ana@demo.cl',
    'first_name': 'Ana',
    'last_name': 'Díaz',
  },
  'company': {'id': 'c1', 'name': 'Estudio Rojo', 'slug': 'estudio-rojo'},
  'membership': {'role': 'worker', 'role_display': 'Trabajador'},
  'worker': {'id': 'w1', 'name': 'Ana Díaz'},
  'permissions': ['bookings.own.read', 'catalog.read'],
  'features': {'bookings': true, 'inventory': false},
  'modules': {'agenda': true, 'inventory': false, 'customers': false},
  'billing_state': 'usable',
  'subscription': {
    'plan': {'code': 'pro', 'name': 'Pro'},
    'effective_status': 'active',
    'days_remaining': 12,
  },
  'branches': [
    {'id': 'b1', 'name': 'Centro', 'timezone': 'America/Santiago'},
  ],
  'companies': [
    {'id': 'c1', 'name': 'Estudio Rojo'},
    {'id': 'c2', 'name': 'Otra Empresa'},
  ],
  'sync_resources': ['branches', 'bookings'],
};

void main() {
  test('Bootstrap exposes identity, permissions and modules', () {
    final bootstrap = Bootstrap.fromJson(_bootstrapJson());

    expect(bootstrap.userName, 'Ana Díaz');
    expect(bootstrap.companyName, 'Estudio Rojo');
    expect(bootstrap.role, 'Trabajador');
    expect(bootstrap.workerId, 'w1');
    expect(bootstrap.workerName, 'Ana Díaz');
    expect(bootstrap.permissions, contains('bookings.own.read'));
    expect(bootstrap.moduleEnabled('agenda'), isTrue);
    expect(bootstrap.moduleEnabled('inventory'), isFalse);
    expect(bootstrap.billingState, 'usable');
    expect(bootstrap.syncResources, ['branches', 'bookings']);
    expect(bootstrap.branches.single['timezone'], 'America/Santiago');
  });

  test('Bootstrap roundtrip keeps companies and worker', () {
    final bootstrap = Bootstrap.fromJson(_bootstrapJson());

    final restored = Bootstrap.fromJson(bootstrap.toJson());

    expect(restored.companies, hasLength(2));
    expect(restored.companies.last['name'], 'Otra Empresa');
    expect(restored.workerName, 'Ana Díaz');
    expect(restored.hasSubscription, isTrue);
  });

  test('Bootstrap tolerates missing optional sections', () {
    final bootstrap = Bootstrap.fromJson({
      'user': {'email': 'sin@empresa.cl'},
      'company': {},
      'membership': {},
    });

    expect(bootstrap.userName, 'sin@empresa.cl');
    expect(bootstrap.permissions, isEmpty);
    expect(bootstrap.branches, isEmpty);
    expect(bootstrap.moduleEnabled('agenda'), isFalse);
    expect(bootstrap.hasSubscription, isFalse);
  });

  test('Bootstrap exposes white-label branding and booking url', () {
    final json = _bootstrapJson();
    json['company'] = {
      'id': 'c1',
      'name': 'Estudio Rojo SpA',
      'display_name': 'Estudio Rojo',
      'slug': 'estudio-rojo',
      'primary_color': '#10B981',
      'secondary_color': '#047857',
      'logo_url': 'http://127.0.0.1:8000/media/company-logos/estudio-rojo.png',
      'booking_url': 'http://127.0.0.1:8000/b/estudio-rojo/',
    };

    final bootstrap = Bootstrap.fromJson(json);

    expect(bootstrap.companyName, 'Estudio Rojo');
    expect(bootstrap.branding.primary, const Color(0xFF10B981));
    expect(bootstrap.branding.secondary, const Color(0xFF047857));
    expect(bootstrap.branding.hasLogo, isTrue);
    expect(
      bootstrap.companyBookingUrl,
      'http://127.0.0.1:8000/b/estudio-rojo/',
    );
  });

  test('StockRow detects low stock against the product reorder point', () {
    final product = ProductRecord({
      'id': 'p1',
      'name': 'Shampoo',
      'reorder_point': '5.000',
    });
    final row = StockRow({
      'product': 'p1',
      'quantity': '4.000',
      'warehouse_name': 'Bodega',
    }, product);

    expect(row.lowStock, isTrue);
    expect(row.quantity, 4);
  });

  test('ProductRecord usa min_stock como umbral de alerta', () {
    final product = ProductRecord({
      'id': 'p1', 'name': 'Tinte', 'reorder_point': '5.000', 'min_stock': '2.000',
    });

    expect(product.alertThreshold, 2);
    expect(ProductRecord({'reorder_point': '5.000'}).alertThreshold, 5);
  });

  test('StockRow expone disponible, reservado y variante', () {
    final row = StockRow({
      'product': 'p1',
      'quantity': '3.000',
      'reserved': '0.000',
      'available': '3.000',
      'variant_name': 'Rubio / M',
      'low_stock': true,
    }, ProductRecord({'id': 'p1', 'min_stock': '2.000'}));

    expect(row.available, 3);
    expect(row.reserved, 0);
    expect(row.variantName, 'Rubio / M');
    expect(row.lowStock, isTrue);
  });

  test('ProductVariantRecord parsea precio y SKU', () {
    final variant = ProductVariantRecord({
      'id': 'v1', 'product': 'p1', 'name': 'Rubio / M', 'sku': 'SKU-1-RM',
      'price': '2500.00', 'active': true,
    });

    expect(variant.id, 'v1');
    expect(variant.productId, 'p1');
    expect(variant.sku, 'SKU-1-RM');
    expect(variant.price, 2500);
    expect(variant.active, isTrue);
  });

  test('CustomerRecord expone el perfil CRM y sus etiquetas', () {
    final customer = CustomerRecord({
      'id': 'customer-1',
      'first_name': 'Ana',
      'last_name': 'Díaz',
      'email': 'ana@example.com',
      'phone': '+56911111111',
      'address': 'Providencia',
      'birth_date': '1995-04-12',
      'preferred_worker_name': 'Paula Rojas',
      'tags': ['Frecuente', 'Coloración'],
      'active': true,
    });

    expect(customer.name, 'Ana Díaz');
    expect(customer.email, 'ana@example.com');
    expect(customer.phone, '+56911111111');
    expect(customer.address, 'Providencia');
    expect(customer.birthDate, '1995-04-12');
    expect(customer.preferredWorkerName, 'Paula Rojas');
    expect(customer.tags, ['Frecuente', 'Coloración']);
    expect(customer.active, isTrue);
  });

  test('BatchRecord interpreta vencimiento y estado', () {
    final record = BatchRecord({
      'id': 'b1', 'lot_code': 'L-1', 'product_name': 'Tinte', 'warehouse_name': 'Central',
      'expires_on': '2027-01-15', 'quantity': '4.000', 'expiry_status': 'expiring',
      'variant_name': 'Rubio / M',
    });
    expect(record.lotCode, 'L-1');
    expect(record.expiresOn, DateTime(2027, 1, 15));
    expect(record.quantity, 4);
    expect(record.isExpiring, isTrue);
    expect(record.variantName, 'Rubio / M');
  });

  test('SerialRecord interpreta estado y venta', () {
    final record = SerialRecord({
      'serial': 'SN-1', 'status_display': 'Vendida', 'product_name': 'Tinte',
      'warehouse_name': 'Central', 'sale_number': 'VTA-1234',
    });
    expect(record.serial, 'SN-1');
    expect(record.statusDisplay, 'Vendida');
    expect(record.saleNumber, 'VTA-1234');
  });

  test('ProductRecord expone seguimiento de lotes y series', () {
    final product = ProductRecord({
      'id': 'p1', 'track_batches': true, 'track_serials': false,
    });

    expect(product.trackBatches, isTrue);
    expect(product.trackSerials, isFalse);
  });

  test('PurchaseRecord expone líneas, pagos y saldo', () {
    final purchase = PurchaseRecord({
      'id': 'po-9', 'number': 'OC-101', 'status': 'partially_received',
      'total': '5000.0000', 'paid_amount': '2000.00', 'balance_due': '3000.00',
      'payment_status_display': 'Abonada', 'due_date': '2026-12-20',
      'lines': [
        {'id': 'line-9', 'product_name': 'Afeitado', 'product_sku': 'SKU-9',
         'quantity': '5.000', 'received_quantity': '2.000', 'pending_quantity': '3.000'},
      ],
      'payments': [
        {'id': 'pay-9', 'amount': '2000.00', 'method_display': 'Transferencia'},
      ],
    });

    expect(purchase.dueDate, '2026-12-20');
    expect(purchase.paymentStatusDisplay, 'Abonada');
    expect(purchase.lines.single.pendingQuantity, '3.000');
    expect(purchase.lines.single.productSku, 'SKU-9');
    expect(purchase.payments.single.methodDisplay, 'Transferencia');
  });

  test('TransferRecord expone bodegas, líneas y series', () {
    final transfer = TransferRecord({
      'id': 'tr-9', 'number': 'TR-101', 'from_warehouse_name': 'Central',
      'to_warehouse_name': 'Anexo', 'status_display': 'Despachada',
      'lines': [
        {'id': 'tl-9', 'product_name': 'Cera', 'product_sku': 'SKU-8',
         'quantity': '2.000', 'received_quantity': '0.000', 'serials': ['SN-1', 'SN-2']},
      ],
    });

    expect(transfer.fromWarehouseName, 'Central');
    expect(transfer.statusDisplay, 'Despachada');
    expect(transfer.lines.single.serials, ['SN-1', 'SN-2']);
    expect(transfer.lines.single.receivedQuantity, '0.000');
  });

  test('AppState separa lotes vencidos y por vencer', () {
    final app = _CacheAppState({
      'batches': [
        {'lot_code': 'L-OK', 'expiry_status': 'ok', 'expires_on': _dateIn(200)},
        {'lot_code': 'L-30', 'expiry_status': 'expiring', 'expires_on': _dateIn(10)},
        {'lot_code': 'L-VIEJO', 'expiry_status': 'expired', 'expires_on': _dateIn(-2)},
      ],
    });

    expect(app.batchesExpired.map((batch) => batch.lotCode), ['L-VIEJO']);
    expect(app.batchesExpiring(30).map((batch) => batch.lotCode), ['L-30']);
  });
}
