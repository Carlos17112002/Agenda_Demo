import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/formatters.dart';
import '../core/theme.dart';
import '../data/api_client.dart';
import '../data/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';
import 'purchases_screen.dart';
import 'transfers_screen.dart';

class InventoryScreen extends StatefulWidget {
  const InventoryScreen({super.key});

  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> {
  bool _onlyLow = false;

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final products = app.products;
    final rows = app.stockRows;
    final totals = <String, double>{};
    for (final row in rows) {
      final product = row.product;
      if (product == null) continue;
      totals[product.id] = (totals[product.id] ?? 0) + row.quantity;
    }
    final lowCount = products
        .where((product) => _isLow(product, totals[product.id] ?? 0))
        .length;
    final visible = _onlyLow
        ? products
              .where((product) => _isLow(product, totals[product.id] ?? 0))
              .toList()
        : products;
    final canWrite = app.can('inventory.write');
    final enabled = app.moduleEnabled('inventory');

    return Scaffold(
      floatingActionButton: enabled && canWrite
          ? FloatingActionButton.extended(
              onPressed: () => _openMovement(context),
              icon: const Icon(Icons.swap_vert_rounded),
              label: const Text('Movimiento'),
            )
          : null,
      body: SafeArea(
        child: RefreshIndicator(
          color: Theme.of(context).colorScheme.primary,
          onRefresh: () => context.read<AppState>().refreshAll(),
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.only(bottom: 120),
            children: [
              ScreenHeader(
                title: 'Inventario',
                subtitle:
                    '${app.warehouses.length} bodegas · ${products.length} productos',
                trailing: IconButton(
                  tooltip: 'Sincronizar',
                  onPressed: app.busy
                      ? null
                      : () => context.read<AppState>().refreshAll(),
                  icon: const Icon(Icons.sync_rounded),
                ),
              ),
              const SyncBanner(),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20),
                child: Row(
                  children: [
                    _Metric(value: '${products.length}', label: 'PRODUCTOS'),
                    const SizedBox(width: 10),
                    _Metric(value: '$lowCount', label: 'BAJO MÍNIMO'),
                    const SizedBox(width: 10),
                    _Metric(
                      value: '${app.warehouses.length}',
                      label: 'BODEGAS',
                    ),
                  ],
                ),
              ),
              if (app.can('purchases.read'))
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 10, 20, 0),
                  child: Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => const PurchasesScreen(),
                            ),
                          ),
                          icon: const Icon(Icons.shopping_cart_outlined),
                          label: const Text('Compras'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => const TransfersScreen(),
                            ),
                          ),
                          icon: const Icon(Icons.swap_horiz_rounded),
                          label: const Text('Traspasos'),
                        ),
                      ),
                    ],
                  ),
                ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 18, 20, 4),
                child: Wrap(
                  spacing: 8,
                  children: [
                    ChoiceChip(
                      label: const Text('Todo el stock'),
                      selected: !_onlyLow,
                      onSelected: (_) => setState(() => _onlyLow = false),
                      selectedColor: Theme.of(context).colorScheme.secondary,
                      backgroundColor: context.palette.surface,
                      side: BorderSide(color: context.palette.border),
                      labelStyle: TextStyle(
                        color: !_onlyLow
                            ? Theme.of(context).colorScheme.onSecondary
                            : context.palette.muted,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    ChoiceChip(
                      label: Text('Bajo mínimo ($lowCount)'),
                      selected: _onlyLow,
                      onSelected: (_) => setState(() => _onlyLow = true),
                      selectedColor: Theme.of(context).colorScheme.secondary,
                      backgroundColor: context.palette.surface,
                      side: BorderSide(color: context.palette.border),
                      labelStyle: TextStyle(
                        color: _onlyLow
                            ? Theme.of(context).colorScheme.onSecondary
                            : context.palette.muted,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
              if (enabled)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 14, 20, 0),
                  child: BatchSection(
                    expiring: app.batchesExpiring(30),
                    expired: app.batchesExpired,
                    onSearch: () => _openSerialSearch(app),
                  ),
                ),
              if (!enabled)
                const EmptyState(
                  icon: Icons.lock_outline_rounded,
                  title: 'Inventario no incluido',
                  message:
                      'El plan actual no incluye inventario o tu rol no tiene acceso.',
                )
              else if (visible.isEmpty)
                EmptyState(
                  icon: Icons.inventory_2_outlined,
                  title: _onlyLow ? 'Sin alertas de stock' : 'Sin productos',
                  message: _onlyLow
                      ? 'Ningún producto está en su punto de reorden.'
                      : 'Desliza hacia abajo para sincronizar el catálogo de productos.',
                  action: canWrite
                      ? OutlinedButton(
                          onPressed: () => _openMovement(context),
                          child: const Text('Registrar movimiento'),
                        )
                      : null,
                )
              else ...[
                const SectionLabel('Catálogo'),
                for (final product in visible)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                    child: _ProductCard(
                      product: product,
                      quantity: totals[product.id] ?? 0,
                      rows: rows
                          .where((row) => row.product?.id == product.id)
                          .toList(),
                      low: _isLow(product, totals[product.id] ?? 0),
                      canWrite: canWrite,
                      onTap: () => _openDetail(context, product, rows),
                    ),
                  ),
              ],
              _PendingMovements(),
            ],
          ),
        ),
      ),
    );
  }

  static bool _isLow(ProductRecord product, double quantity) =>
      product.alertThreshold > 0 && quantity <= product.alertThreshold;

  Future<void> _openDetail(
    BuildContext context,
    ProductRecord product,
    List<StockRow> rows,
  ) async {
    final app = context.read<AppState>();
    final canWrite = app.can('inventory.write');
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.palette.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        final productRows = rows
            .where((row) => row.product?.id == product.id)
            .toList();
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(22),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  product.name,
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w900,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  '${product.sku.isEmpty ? 'Sin SKU' : product.sku} · ${formatMoney(product.price)}',
                  style: TextStyle(
                    color: context.palette.muted,
                    fontSize: 12.5,
                  ),
                ),
                const SizedBox(height: 16),
                if (productRows.isEmpty)
                  Text(
                    'Sin existencias registradas en las bodegas sincronizadas.',
                    style: TextStyle(color: context.palette.muted),
                  )
                else
                  for (final row in productRows)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  row.warehouseName.isEmpty
                                      ? 'Bodega'
                                      : row.warehouseName,
                                  style: const TextStyle(fontSize: 13.5),
                                ),
                                if (row.variantName.isNotEmpty)
                                  Text(
                                    row.variantName,
                                    style: TextStyle(
                                      color: context.palette.muted,
                                      fontSize: 11.5,
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text(
                                formatQuantity(row.available),
                                style: TextStyle(
                                  fontWeight: FontWeight.w800,
                                  color: row.lowStock
                                      ? Theme.of(context).colorScheme.error
                                      : context.palette.onSurface,
                                ),
                              ),
                              Text(
                                'disp. · ${formatQuantity(row.quantity)} total',
                                style: TextStyle(
                                  color: context.palette.muted,
                                  fontSize: 10.5,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                const SizedBox(height: 8),
                Text(
                  'Mínimo: ${formatQuantity(product.alertThreshold)}',
                  style: TextStyle(
                    color: context.palette.muted,
                    fontSize: 12,
                  ),
                ),
                if (canWrite) ...[
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: () {
                      Navigator.pop(sheetContext);
                      _openMovement(context, product: product);
                    },
                    child: const Text('Registrar movimiento'),
                  ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _openMovement(
    BuildContext context, {
    ProductRecord? product,
  }) async {
    final app = context.read<AppState>();
    if (app.products.isEmpty || app.warehouses.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Sincroniza productos y bodegas antes de registrar un movimiento.',
          ),
        ),
      );
      return;
    }
    final payload = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.palette.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => MovementSheet(
        products: app.products,
        warehouses: app.warehouses,
        variantsFor: app.variantsFor,
        product: product,
      ),
    );
    if (payload == null || !context.mounted) return;
    await app.queueOperation('inventory.movement', payload);
    if (!context.mounted) return;
    final conflict = app.outboxItems
        .where((item) => !item.pending)
        .toList();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          conflict.isNotEmpty
              ? conflict.last.error ?? 'El movimiento quedó con conflicto.'
              : 'Movimiento registrado',
        ),
        backgroundColor: conflict.isNotEmpty
            ? Theme.of(context).colorScheme.error
            : context.palette.surfaceAlt,
      ),
    );
  }

  Future<void> _openSerialSearch(AppState app) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.palette.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => _SerialSearchSheet(app: app),
    );
  }
}

class BatchSection extends StatelessWidget {
  const BatchSection({
    super.key,
    required this.expiring,
    required this.expired,
    required this.onSearch,
  });

  final List<BatchRecord> expiring;
  final List<BatchRecord> expired;
  final VoidCallback onSearch;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text('Lotes', style: theme.textTheme.titleMedium),
                const Spacer(),
                TextButton.icon(
                  onPressed: onSearch,
                  icon: const Icon(Icons.qr_code_2),
                  label: const Text('Buscar serie'),
                ),
              ],
            ),
            if (expired.isNotEmpty) ...[
              Text('Vencidos', style: theme.textTheme.labelLarge),
              ...expired.map(
                (batch) => _BatchLine(batch: batch, tone: Colors.red),
              ),
            ],
            if (expiring.isNotEmpty) ...[
              Text('Por vencer (30 días)', style: theme.textTheme.labelLarge),
              ...expiring.map(
                (batch) => _BatchLine(batch: batch, tone: Colors.orange),
              ),
            ],
            if (expired.isEmpty && expiring.isEmpty)
              Text('Sin lotes por vencer.', style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _BatchLine extends StatelessWidget {
  const _BatchLine({required this.batch, required this.tone});

  final BatchRecord batch;
  final Color tone;

  @override
  Widget build(BuildContext context) {
    final vence = batch.expiresOn == null
        ? ''
        : ' · vence ${batch.expiresOn!.day}/${batch.expiresOn!.month}/${batch.expiresOn!.year}';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(Icons.inventory_2_outlined, size: 16, color: tone),
          const SizedBox(width: 8),
          Text(
            batch.lotCode,
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800),
          ),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              '${batch.productName} · ${formatQuantity(batch.quantity)}$vence',
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}

class _SerialSearchSheet extends StatefulWidget {
  const _SerialSearchSheet({required this.app});

  final AppState app;

  @override
  State<_SerialSearchSheet> createState() => _SerialSearchSheetState();
}

class _SerialSearchSheetState extends State<_SerialSearchSheet> {
  final _query = TextEditingController();
  List<SerialRecord> _results = const [];
  String? _error;
  bool _loading = false;
  bool _searched = false;

  @override
  void dispose() {
    _query.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final q = _query.text.trim();
    if (q.length < 2) {
      setState(() {
        _error = 'Escribe al menos 2 caracteres.';
        _results = const [];
        _searched = false;
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await widget.app.searchSerials(q);
      if (!mounted) return;
      setState(() {
        _results = results;
        _searched = true;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(
        22,
        18,
        22,
        22 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Buscar serie',
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _query,
              textInputAction: TextInputAction.search,
              onSubmitted: (_) => _search(),
              decoration: InputDecoration(
                labelText: 'Número de serie',
                suffixIcon: IconButton(
                  tooltip: 'Buscar',
                  onPressed: _loading ? null : _search,
                  icon: const Icon(Icons.search_rounded),
                ),
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              ErrorNote(_error!),
            ],
            if (_loading) ...[
              const SizedBox(height: 16),
              const Center(child: CircularProgressIndicator()),
            ] else if (_searched && _results.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 16),
                child: Text(
                  'Sin resultados para esa serie.',
                  style: TextStyle(color: context.palette.muted),
                ),
              )
            else
              for (final serial in _results)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.qr_code_2),
                  title: Text(serial.serial),
                  subtitle: Text(
                    [
                      serial.productName,
                      serial.statusDisplay,
                      serial.warehouseName,
                      if (serial.saleNumber.isNotEmpty) 'Venta ${serial.saleNumber}',
                    ].where((part) => part.isNotEmpty).join(' · '),
                  ),
                ),
          ],
        ),
      ),
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 12),
        decoration: BoxDecoration(
          color: context.palette.surface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: context.palette.border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              value,
              style: TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w900,
                color: Theme.of(context).colorScheme.primary,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              style: TextStyle(
                color: context.palette.muted,
                fontSize: 9.5,
                letterSpacing: 1.2,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ProductCard extends StatelessWidget {
  const _ProductCard({
    required this.product,
    required this.quantity,
    required this.rows,
    required this.low,
    required this.canWrite,
    required this.onTap,
  });

  final ProductRecord product;
  final double quantity;
  final List<StockRow> rows;
  final bool low;
  final bool canWrite;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      onTap: onTap,
      child: Row(
        children: [
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(
              color: low
                  ? Theme.of(context).colorScheme.error
                  : context.palette.border,
              borderRadius: BorderRadius.circular(13),
            ),
            alignment: Alignment.center,
            child: Icon(
              low ? Icons.warning_amber_rounded : Icons.inventory_2_outlined,
              color: low
                  ? Theme.of(context).colorScheme.onError
                  : context.palette.muted,
              size: 22,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  product.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontWeight: FontWeight.w800,
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  '${product.sku.isEmpty ? 'Sin SKU' : product.sku} · ${rows.length} bodegas',
                  style: TextStyle(
                    color: context.palette.muted,
                    fontSize: 11.5,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                formatQuantity(quantity),
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.w900,
                  color: low
                      ? Theme.of(context).colorScheme.error
                      : context.palette.onSurface,
                ),
              ),
              if (product.alertThreshold > 0)
                Text(
                  'mín. ${formatQuantity(product.alertThreshold)}',
                  style: TextStyle(
                    color: context.palette.muted,
                    fontSize: 10.5,
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class MovementSheet extends StatefulWidget {
  const MovementSheet({
    required this.products,
    required this.warehouses,
    required this.variantsFor,
    this.product,
    super.key,
  });

  final List<ProductRecord> products;
  final List<WarehouseRecord> warehouses;
  final List<ProductVariantRecord> Function(String productId) variantsFor;
  final ProductRecord? product;

  @override
  State<MovementSheet> createState() => _MovementSheetState();
}

class _MovementSheetState extends State<MovementSheet> {
  final _quantity = TextEditingController();
  final _unitCost = TextEditingController();
  final _note = TextEditingController();
  final _lotCode = TextEditingController();
  final _expiresOn = TextEditingController();
  final _serials = TextEditingController();
  String _kind = 'entry';
  String? _productId;
  String? _warehouseId;
  String _variantId = '';
  String? _error;

  @override
  void initState() {
    super.initState();
    _productId = widget.product?.id ??
        (widget.products.isNotEmpty ? widget.products.first.id : null);
    _warehouseId =
        widget.warehouses.isNotEmpty ? widget.warehouses.first.id : null;
  }

  @override
  void dispose() {
    _quantity.dispose();
    _unitCost.dispose();
    _note.dispose();
    _lotCode.dispose();
    _expiresOn.dispose();
    _serials.dispose();
    super.dispose();
  }

  ProductRecord? get _product {
    for (final product in widget.products) {
      if (product.id == _productId) return product;
    }
    return null;
  }

  void _submit() {
    final quantity = double.tryParse(_quantity.text.replaceAll(',', '.'));
    if (_productId == null || _warehouseId == null) {
      setState(() => _error = 'Selecciona producto y bodega.');
      return;
    }
    if (quantity == null || quantity <= 0) {
      setState(() => _error = 'Indica una cantidad mayor a cero.');
      return;
    }
    final product = _product;
    final payload = <String, dynamic>{
      'warehouse': _warehouseId,
      'product': _productId,
      'kind': _kind,
      'quantity': quantity.toStringAsFixed(3),
      'note': _note.text.trim(),
    };
    if (_variantId.isNotEmpty) {
      payload['variant'] = _variantId;
    }
    final cost = double.tryParse(_unitCost.text.replaceAll(',', '.'));
    if (_kind == 'entry' && cost != null) {
      payload['unit_cost'] = cost.toStringAsFixed(4);
    }
    if (product != null && product.trackBatches) {
      final lot = _lotCode.text.trim();
      final expires = _expiresOn.text.trim();
      if (lot.isEmpty || expires.isEmpty) {
        setState(() => _error = 'Ingresa lote y fecha de vencimiento.');
        return;
      }
      payload['lot_code'] = lot;
      payload['expires_on'] = expires;
    }
    if (product != null && product.trackSerials) {
      final serials = _serials.text
          .split(RegExp(r'[\n,]'))
          .map((value) => value.trim())
          .where((value) => value.isNotEmpty)
          .toList();
      if (serials.length != quantity.round()) {
        setState(() => _error = 'Registra una serie por unidad.');
        return;
      }
      payload['serials'] = serials;
    }
    Navigator.pop(context, payload);
  }

  @override
  Widget build(BuildContext context) {
    final product = _product;
    final variants =
        _productId == null
            ? <ProductVariantRecord>[]
            : widget.variantsFor(_productId!);
    return Padding(
      padding: EdgeInsets.fromLTRB(
        22,
        18,
        22,
        22 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Movimiento de stock',
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900),
            ),
            const SizedBox(height: 16),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(
                  value: 'entry',
                  label: Text('Entrada'),
                  icon: Icon(Icons.south_west_rounded, size: 16),
                ),
                ButtonSegment(
                  value: 'exit',
                  label: Text('Salida'),
                  icon: Icon(Icons.north_east_rounded, size: 16),
                ),
              ],
              selected: {_kind},
              onSelectionChanged: (value) =>
                  setState(() => _kind = value.first),
              style: SegmentedButton.styleFrom(
                backgroundColor: context.palette.surface,
                foregroundColor: context.palette.muted,
                selectedBackgroundColor: Theme.of(
                  context,
                ).colorScheme.secondary,
                selectedForegroundColor: Theme.of(
                  context,
                ).colorScheme.onSecondary,
                side: BorderSide(color: context.palette.border),
              ),
            ),
            const SizedBox(height: 14),
            _Picker(
              label: 'Producto',
              value: _productId,
              items: {for (final product in widget.products) product.id: product.name},
              onChanged: (value) => setState(() {
                _productId = value;
                _variantId = '';
              }),
            ),
            if (variants.isNotEmpty) ...[
              const SizedBox(height: 12),
              _Picker(
                label: 'Variante',
                value: _variantId,
                items: {
                  '': 'Sin variante',
                  for (final variant in variants) variant.id: variant.name,
                },
                onChanged: (value) => setState(() => _variantId = value ?? ''),
              ),
            ],
            const SizedBox(height: 12),
            _Picker(
              label: 'Bodega',
              value: _warehouseId,
              items: {
                for (final warehouse in widget.warehouses)
                  warehouse.id: warehouse.name,
              },
              onChanged: (value) => setState(() => _warehouseId = value),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _quantity,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(labelText: 'Cantidad'),
            ),
            if (product?.trackBatches ?? false) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _lotCode,
                decoration: const InputDecoration(labelText: 'Código de lote'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _expiresOn,
                keyboardType: TextInputType.datetime,
                decoration: const InputDecoration(
                  labelText: 'Vence (AAAA-MM-DD)',
                ),
              ),
            ],
            if (product?.trackSerials ?? false) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _serials,
                maxLines: 3,
                decoration: const InputDecoration(
                  labelText: 'Series (una por línea)',
                  helperText: 'Registra una serie por unidad',
                ),
              ),
            ],
            if (_kind == 'entry') ...[
              const SizedBox(height: 12),
              TextField(
                controller: _unitCost,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Costo unitario (opcional)',
                ),
              ),
            ],
            const SizedBox(height: 12),
            TextField(
              controller: _note,
              maxLines: 2,
              decoration: const InputDecoration(
                labelText: 'Nota (opcional)',
                hintText: 'Recepción, merma, ajuste…',
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              ErrorNote(_error!),
            ],
            const SizedBox(height: 18),
            FilledButton(
              onPressed: _submit,
              child: const Text('Guardar movimiento'),
            ),
            const SizedBox(height: 8),
            Text(
              'Si no hay conexión, el movimiento queda en la cola y se aplica al reconectar.',
              style: TextStyle(color: context.palette.muted, fontSize: 11.5),
            ),
          ],
        ),
      ),
    );
  }
}

class _PendingMovements extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final pending = context
        .watch<AppState>()
        .outboxItems
        .where((item) => item.type == 'inventory.movement')
        .toList();
    if (pending.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionLabel('Movimientos en cola'),
        for (final item in pending)
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
            child: SurfaceCard(
              padding: const EdgeInsets.symmetric(
                horizontal: 14,
                vertical: 12,
              ),
              child: Row(
                children: [
                  Icon(
                    item.pending
                        ? Icons.schedule_send_rounded
                        : Icons.error_outline_rounded,
                    size: 18,
                    color: item.pending
                        ? context.palette.muted
                        : Theme.of(context).colorScheme.error,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${item.payload['kind'] == 'exit' ? 'Salida' : 'Entrada'} · '
                          '${item.payload['quantity']} unidades',
                          style: const TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        if (item.error != null)
                          Text(
                            item.error!,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              color: context.palette.muted,
                              fontSize: 11,
                            ),
                          ),
                        if (item.error != null)
                          TextButton(
                            onPressed: () => context
                                .read<AppState>()
                                .discardOutbox(item.clientId),
                            child: const Text('Descartar'),
                          ),
                      ],
                    ),
                  ),
                  StatusPill(
                    label: item.pending ? 'Pendiente' : 'Conflicto',
                    tone: item.pending ? 'warning' : 'danger',
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

class _Picker extends StatelessWidget {
  const _Picker({
    required this.label,
    required this.value,
    required this.items,
    required this.onChanged,
  });

  final String label;
  final String? value;
  final Map<String, String> items;
  final ValueChanged<String?> onChanged;

  @override
  Widget build(BuildContext context) {
    return DropdownButtonFormField<String>(
      initialValue: items.containsKey(value) ? value : null,
      isExpanded: true,
      decoration: InputDecoration(labelText: label),
      dropdownColor: context.palette.surface,
      items: [
        for (final entry in items.entries)
          DropdownMenuItem(
            value: entry.key,
            child: Text(entry.value, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: onChanged,
    );
  }
}
