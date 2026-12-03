import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/formatters.dart';
import '../data/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class PurchasesScreen extends StatefulWidget {
  const PurchasesScreen({super.key});

  @override
  State<PurchasesScreen> createState() => _PurchasesScreenState();
}

class _PurchasesScreenState extends State<PurchasesScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<AppState>().loadPurchasingData();
    });
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final canWrite = app.can('purchases.write');
    return Scaffold(
      floatingActionButton: canWrite
          ? FloatingActionButton.extended(
              onPressed: () => _openCreate(context),
              icon: const Icon(Icons.add_rounded),
              label: const Text('Nueva compra'),
            )
          : null,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => context.read<AppState>().loadPurchasingData(),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 120),
            children: [
              const ScreenHeader(
                title: 'Compras',
                subtitle: 'Órdenes, recepciones y pagos',
              ),
              if (app.purchasingError != null) ErrorNote(app.purchasingError!),
              if (app.purchasingBusy) const LinearProgressIndicator(),
              if (app.purchases.isEmpty && !app.purchasingBusy)
                const EmptyState(
                  icon: Icons.shopping_cart_outlined,
                  title: 'Sin compras',
                  message: 'Crea una orden para recibir stock.',
                ),
              for (final purchase in app.purchases) ...[
                const SizedBox(height: 10),
                _PurchaseCard(purchase: purchase, canWrite: canWrite),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _openCreate(BuildContext context) async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => const PurchaseCreateSheet(),
    );
    if (created == true && context.mounted) {
      context.read<AppState>().loadPurchasingData();
    }
  }
}

class _PurchaseCard extends StatelessWidget {
  const _PurchaseCard({required this.purchase, required this.canWrite});

  final PurchaseRecord purchase;
  final bool canWrite;

  String get _tone => switch (purchase.status) {
    'received' => 'success',
    'canceled' => 'danger',
    'partially_received' || 'ordered' => 'warning',
    _ => 'neutral',
  };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final due = purchase.dueDate.isEmpty ? '' : ' · vence ${purchase.dueDate}';
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      purchase.number,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    Text(
                      '${purchase.supplierName} · ${purchase.warehouseName}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              StatusPill(label: purchase.statusDisplay, tone: _tone),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Total ${formatMoney(purchase.total)} · '
            'Pagado ${formatMoney(purchase.paidAmount)} · '
            'Saldo ${formatMoney(purchase.balanceDue)}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          Text(
            'Pago: ${purchase.paymentStatusDisplay}$due',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          if (purchase.payments.isNotEmpty)
            Text(
              'Último pago: ${purchase.payments.last.methodDisplay} '
              '${formatMoney(purchase.payments.last.amount)}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              if (canWrite && purchase.status == 'draft')
                OutlinedButton(
                  onPressed: () => app.submitPurchase(purchase.id),
                  child: const Text('Pedir'),
                ),
              if (canWrite &&
                  (purchase.status == 'ordered' ||
                      purchase.status == 'partially_received'))
                OutlinedButton(
                  onPressed: () =>
                      showModalBottomSheet<bool>(
                        context: context,
                        isScrollControlled: true,
                        builder: (_) =>
                            PurchaseReceiveSheet(purchase: purchase),
                      ).then((done) {
                        if (done == true) app.loadPurchasingData();
                      }),
                  child: const Text('Recibir'),
                ),
              if (canWrite &&
                  purchase.status != 'canceled' &&
                  purchase.status != 'received')
                OutlinedButton(
                  onPressed: () =>
                      showModalBottomSheet<bool>(
                        context: context,
                        isScrollControlled: true,
                        builder: (_) =>
                            PurchasePaymentSheet(purchase: purchase),
                      ).then((done) {
                        if (done == true) app.loadPurchasingData();
                      }),
                  child: const Text('Pagar'),
                ),
              if (canWrite &&
                  purchase.status != 'canceled' &&
                  purchase.status != 'received')
                OutlinedButton(
                  onPressed: () =>
                      app.cancelPurchase(purchase.id, 'Cancelada desde la app'),
                  child: const Text('Anular'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class PurchaseReceiveSheet extends StatefulWidget {
  const PurchaseReceiveSheet({super.key, required this.purchase});
  final PurchaseRecord purchase;

  @override
  State<PurchaseReceiveSheet> createState() => _PurchaseReceiveSheetState();
}

class _PurchaseReceiveSheetState extends State<PurchaseReceiveSheet> {
  late final Map<String, TextEditingController> _controllers = {
    for (final line in widget.purchase.lines)
      if (!line.trackSerials)
        line.id: TextEditingController(text: line.pendingQuantity),
  };
  late final Map<String, TextEditingController> _lotCodes = {
    for (final line in widget.purchase.lines.where((line) => line.trackBatches))
      line.id: TextEditingController(text: line.lotCode),
  };
  late final Map<String, TextEditingController> _expiresOn = {
    for (final line in widget.purchase.lines.where((line) => line.trackBatches))
      line.id: TextEditingController(text: line.expiresOn),
  };
  late final Map<String, TextEditingController> _serials = {
    for (final line in widget.purchase.lines.where((line) => line.trackSerials))
      line.id: TextEditingController(),
  };
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    for (final controller in <TextEditingController>[
      ..._controllers.values,
      ..._lotCodes.values,
      ..._expiresOn.values,
      ..._serials.values,
    ]) {
      controller.dispose();
    }
    super.dispose();
  }

  List<String> _parseSerials(String value) => value
      .split(RegExp(r'[\n,]'))
      .map((item) => item.trim())
      .where((item) => item.isNotEmpty)
      .toList();

  Future<void> _submit() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final lines = <Map<String, dynamic>>[];
    for (final line in widget.purchase.lines) {
      final serials = line.trackSerials
          ? _parseSerials(_serials[line.id]!.text)
          : const <String>[];
      final quantity = line.trackSerials ? '${serials.length}' : _controllers[line.id]!.text;
      if ((double.tryParse(quantity) ?? 0) <= 0) continue;
      if (line.trackBatches) {
        final lot = _lotCodes[line.id]!.text.trim();
        final expires = _expiresOn[line.id]!.text.trim();
        if (lot.isEmpty || expires.isEmpty) {
          setState(() {
            _saving = false;
            _error = 'Ingresa lote y fecha de vencimiento.';
          });
          return;
        }
        lines.add({
          'line': line.id, 'quantity': quantity,
          'lot_code': lot, 'expires_on': expires,
        });
        continue;
      }
      lines.add({
        'line': line.id, 'quantity': quantity,
        if (serials.isNotEmpty) 'serials': serials,
      });
    }
    try {
      await context.read<AppState>().receivePurchase(widget.purchase.id, lines);
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() {
        _saving = false;
        _error = '$error';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Recibir ${widget.purchase.number}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (_error != null) ErrorNote(_error!),
          Flexible(
            child: SingleChildScrollView(
              child: Column(
                children: [
                  for (final line in widget.purchase.lines)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (line.trackSerials)
                            TextField(
                              controller: _serials[line.id],
                              maxLines: 3,
                              decoration: InputDecoration(
                                labelText: 'Series (una por línea)',
                                helperText:
                                    '${line.productSku} · pendiente ${line.pendingQuantity}',
                              ),
                            )
                          else
                            TextField(
                              controller: _controllers[line.id],
                              keyboardType: const TextInputType.numberWithOptions(
                                decimal: true,
                              ),
                              decoration: InputDecoration(
                                labelText:
                                    '${line.productSku} · pendiente ${line.pendingQuantity}',
                              ),
                            ),
                          if (line.trackBatches) ...[
                            const SizedBox(height: 8),
                            TextField(
                              controller: _lotCodes[line.id],
                              decoration: const InputDecoration(
                                labelText: 'Código de lote',
                              ),
                            ),
                            const SizedBox(height: 8),
                            TextField(
                              controller: _expiresOn[line.id],
                              keyboardType: TextInputType.datetime,
                              decoration: const InputDecoration(
                                labelText: 'Vence (AAAA-MM-DD)',
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Guardando…' : 'Registrar recepción'),
            ),
          ),
        ],
      ),
    );
  }
}

class PurchasePaymentSheet extends StatefulWidget {
  const PurchasePaymentSheet({super.key, required this.purchase});
  final PurchaseRecord purchase;

  @override
  State<PurchasePaymentSheet> createState() => _PurchasePaymentSheetState();
}

class _PurchasePaymentSheetState extends State<PurchasePaymentSheet> {
  late final TextEditingController _amount = TextEditingController(
    text: widget.purchase.balanceDue,
  );
  final _reference = TextEditingController();
  String _method = 'transfer';
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _amount.dispose();
    _reference.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await context.read<AppState>().payPurchase(
        widget.purchase.id,
        amount: _amount.text,
        method: _method,
        reference: _reference.text,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() {
        _saving = false;
        _error = '$error';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Pagar ${widget.purchase.number}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          Text(
            'Saldo ${formatMoney(widget.purchase.balanceDue)}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          if (_error != null) ErrorNote(_error!),
          TextField(
            controller: _amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Monto'),
          ),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _method,
            decoration: const InputDecoration(labelText: 'Método'),
            items: const [
              DropdownMenuItem(value: 'transfer', child: Text('Transferencia')),
              DropdownMenuItem(value: 'cash', child: Text('Efectivo')),
              DropdownMenuItem(value: 'card', child: Text('Tarjeta')),
              DropdownMenuItem(value: 'check', child: Text('Cheque')),
            ],
            onChanged: (value) => setState(() => _method = value ?? 'transfer'),
          ),
          TextField(
            controller: _reference,
            decoration: const InputDecoration(labelText: 'Referencia'),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Guardando…' : 'Guardar pago'),
            ),
          ),
        ],
      ),
    );
  }
}

class PurchaseCreateSheet extends StatefulWidget {
  const PurchaseCreateSheet({
    super.key,
    this.suppliers,
    this.warehouses,
    this.products,
  });

  final List<SupplierRecord>? suppliers;
  final List<WarehouseRecord>? warehouses;
  final List<ProductRecord>? products;

  @override
  State<PurchaseCreateSheet> createState() => _PurchaseCreateSheetState();
}

class _PurchaseCreateSheetState extends State<PurchaseCreateSheet> {
  String? _supplier;
  String? _warehouse;
  String? _dueDate;
  final _notes = TextEditingController();
  final List<Map<String, dynamic>> _lines = [
    {'product': null, 'quantity': '1', 'unit_cost': '0'},
  ];
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final app = context.read<AppState>();
    final lines = _lines
        .where((line) => line['product'] != null)
        .map(
          (line) => {
            'product': line['product'],
            'quantity': line['quantity'],
            'unit_cost': line['unit_cost'],
          },
        )
        .toList();
    if (_supplier == null || _warehouse == null || lines.isEmpty) {
      setState(() => _error = 'Elige proveedor, bodega y una línea.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await app.createPurchase(
        supplierId: _supplier!,
        warehouseId: _warehouse!,
        dueDate: _dueDate,
        notes: _notes.text,
        lines: lines,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() {
        _saving = false;
        _error = '$error';
      });
    }
  }

  Future<void> _pickDueDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _dueDate == null
          ? now.add(const Duration(days: 7))
          : DateTime.tryParse(_dueDate!) ?? now,
      firstDate: now.subtract(const Duration(days: 1)),
      lastDate: now.add(const Duration(days: 365)),
    );
    if (picked == null) return;
    final month = picked.month.toString().padLeft(2, '0');
    final day = picked.day.toString().padLeft(2, '0');
    setState(() => _dueDate = '${picked.year}-$month-$day');
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final suppliers = widget.suppliers ?? app.suppliers;
    final warehouses = widget.warehouses ?? app.warehouses;
    final products = widget.products ?? app.products;
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: ListView(
        shrinkWrap: true,
        children: [
          Text('Nueva compra', style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _supplier,
            decoration: const InputDecoration(labelText: 'Proveedor'),
            items: [
              for (final supplier in suppliers)
                DropdownMenuItem(
                  value: supplier.id,
                  child: Text(supplier.name),
                ),
            ],
            onChanged: (value) => setState(() => _supplier = value),
          ),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _warehouse,
            decoration: const InputDecoration(labelText: 'Bodega'),
            items: [
              for (final warehouse in warehouses)
                DropdownMenuItem(
                  value: warehouse.id,
                  child: Text(warehouse.name),
                ),
            ],
            onChanged: (value) => setState(() => _warehouse = value),
          ),
          for (var index = 0; index < _lines.length; index++)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      isExpanded: true,
                      initialValue: _lines[index]['product'] as String?,
                      decoration: const InputDecoration(labelText: 'Producto'),
                      items: [
                        for (final product in products)
                          DropdownMenuItem(
                            value: product.id,
                            child: Text('${product.sku} · ${product.name}'),
                          ),
                      ],
                      onChanged: (value) =>
                          setState(() => _lines[index]['product'] = value),
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 90,
                    child: TextFormField(
                      initialValue: '${_lines[index]['quantity']}',
                      decoration: const InputDecoration(labelText: 'Cant.'),
                      onChanged: (value) => _lines[index]['quantity'] = value,
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 100,
                    child: TextFormField(
                      initialValue: '${_lines[index]['unit_cost']}',
                      decoration: const InputDecoration(labelText: 'Costo'),
                      onChanged: (value) => _lines[index]['unit_cost'] = value,
                    ),
                  ),
                ],
              ),
            ),
          TextButton(
            onPressed: () => setState(
              () => _lines.add({
                'product': null,
                'quantity': '1',
                'unit_cost': '0',
              }),
            ),
            child: const Text('Agregar línea'),
          ),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event_outlined),
            title: Text(
              _dueDate == null ? 'Vencimiento opcional' : 'Vence $_dueDate',
            ),
            trailing: _dueDate == null
                ? null
                : IconButton(
                    icon: const Icon(Icons.clear),
                    onPressed: () => setState(() => _dueDate = null),
                  ),
            onTap: _pickDueDate,
          ),
          TextField(
            controller: _notes,
            decoration: const InputDecoration(labelText: 'Notas'),
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _saving ? null : _submit,
            child: Text(_saving ? 'Guardando…' : 'Crear compra'),
          ),
        ],
      ),
    );
  }
}
