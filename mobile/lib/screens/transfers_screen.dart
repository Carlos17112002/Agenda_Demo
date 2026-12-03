import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class TransfersScreen extends StatefulWidget {
  const TransfersScreen({super.key});

  @override
  State<TransfersScreen> createState() => _TransfersScreenState();
}

class _TransfersScreenState extends State<TransfersScreen> {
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
    final canWrite = app.can('inventory.write');
    return Scaffold(
      floatingActionButton: canWrite
          ? FloatingActionButton.extended(
              onPressed: () async {
                final created = await showModalBottomSheet<bool>(
                  context: context,
                  isScrollControlled: true,
                  builder: (_) => const TransferCreateSheet(),
                );
                if (created == true && context.mounted) {
                  context.read<AppState>().loadPurchasingData();
                }
              },
              icon: const Icon(Icons.add_rounded),
              label: const Text('Nuevo traspaso'),
            )
          : null,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => context.read<AppState>().loadPurchasingData(),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 120),
            children: [
              const ScreenHeader(
                title: 'Traspasos',
                subtitle: 'Solicitud, aprobación y recepción',
              ),
              if (app.purchasingError != null) ErrorNote(app.purchasingError!),
              if (app.purchasingBusy) const LinearProgressIndicator(),
              if (app.transfers.isEmpty && !app.purchasingBusy)
                const EmptyState(
                  icon: Icons.swap_horiz_rounded,
                  title: 'Sin traspasos',
                  message: 'Crea un traspaso para mover stock entre bodegas.',
                ),
              for (final transfer in app.transfers) ...[
                const SizedBox(height: 10),
                _TransferCard(transfer: transfer, canWrite: canWrite),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _TransferCard extends StatelessWidget {
  const _TransferCard({required this.transfer, required this.canWrite});

  final TransferRecord transfer;
  final bool canWrite;

  String get _tone => switch (transfer.status) {
    'received' => 'success',
    'canceled' => 'danger',
    'dispatched' => 'warning',
    _ => 'neutral',
  };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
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
                      transfer.number,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    Text(
                      '${transfer.fromWarehouseName} → ${transfer.toWarehouseName}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              StatusPill(label: transfer.statusDisplay, tone: _tone),
            ],
          ),
          for (final line in transfer.lines)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                line.serials.isEmpty
                    ? '${line.productSku} · ${line.quantity} · recibido ${line.receivedQuantity}'
                    : '${line.productSku} · ${line.quantity} · series ${line.serials.length}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              if (canWrite && transfer.status == 'draft')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'request'),
                  child: const Text('Solicitar'),
                ),
              if (canWrite && transfer.status == 'requested')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'approve'),
                  child: const Text('Aprobar'),
                ),
              if (canWrite && transfer.status == 'approved')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'dispatch'),
                  child: const Text('Despachar'),
                ),
              if (canWrite && transfer.status == 'dispatched')
                OutlinedButton(
                  onPressed: () =>
                      showModalBottomSheet<bool>(
                        context: context,
                        isScrollControlled: true,
                        builder: (_) =>
                            TransferReceiveSheet(transfer: transfer),
                      ).then((done) {
                        if (done == true) app.loadPurchasingData();
                      }),
                  child: const Text('Recibir'),
                ),
              if (canWrite &&
                  transfer.status != 'received' &&
                  transfer.status != 'canceled')
                OutlinedButton(
                  onPressed: () =>
                      app.cancelTransfer(transfer.id, 'Cancelado desde la app'),
                  child: const Text('Anular'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class TransferReceiveSheet extends StatefulWidget {
  const TransferReceiveSheet({super.key, required this.transfer});
  final TransferRecord transfer;

  @override
  State<TransferReceiveSheet> createState() => _TransferReceiveSheetState();
}

class _TransferReceiveSheetState extends State<TransferReceiveSheet> {
  late final Map<String, TextEditingController> _controllers = {
    for (final line in widget.transfer.lines)
      line.id: TextEditingController(text: line.quantity),
  };
  final _reason = TextEditingController();
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    _reason.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final lines = widget.transfer.lines.map((line) {
      final serials = line.serials;
      return {
        'line': line.id,
        if (serials.isEmpty) 'received_quantity': _controllers[line.id]!.text,
      };
    }).toList();
    try {
      await context.read<AppState>().receiveTransfer(
        widget.transfer.id,
        lines: lines,
        reason: _reason.text,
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
            'Recibir ${widget.transfer.number}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (_error != null) ErrorNote(_error!),
          Flexible(
            child: SingleChildScrollView(
              child: Column(
                children: [
                  for (final line in widget.transfer.lines)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: line.serials.isEmpty
                          ? TextField(
                              controller: _controllers[line.id],
                              keyboardType:
                                  const TextInputType.numberWithOptions(
                                    decimal: true,
                                  ),
                              decoration: InputDecoration(
                                labelText:
                                    '${line.productSku} · despachado ${line.quantity}',
                              ),
                            )
                          : Padding(
                              padding: const EdgeInsets.only(top: 8),
                              child: Text(
                                '${line.productSku} · series: ${line.serials.join(', ')}',
                              ),
                            ),
                    ),
                  TextField(
                    controller: _reason,
                    minLines: 2,
                    maxLines: 4,
                    decoration: const InputDecoration(
                      labelText: 'Motivo de la diferencia',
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

class TransferCreateSheet extends StatefulWidget {
  const TransferCreateSheet({super.key, this.warehouses, this.products});

  final List<WarehouseRecord>? warehouses;
  final List<ProductRecord>? products;

  @override
  State<TransferCreateSheet> createState() => _TransferCreateSheetState();
}

class _TransferCreateSheetState extends State<TransferCreateSheet> {
  String? _from;
  String? _to;
  final _notes = TextEditingController();
  final List<Map<String, dynamic>> _lines = [
    {'product': null, 'quantity': '1', 'serials': ''},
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
        .map((line) {
          final serials = '${line['serials']}'
              .split(RegExp(r'[\n,]'))
              .map((value) => value.trim())
              .where((value) => value.isNotEmpty)
              .toList();
          return <String, dynamic>{
            'product': line['product'],
            'quantity': line['quantity'],
            if (serials.isNotEmpty) 'serials': serials,
          };
        })
        .toList();
    if (_from == null || _to == null || lines.isEmpty) {
      setState(() => _error = 'Elige bodegas y una línea.');
      return;
    }
    if (_from == _to) {
      setState(() => _error = 'El origen y el destino deben ser distintos.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await app.createTransfer(
        fromWarehouseId: _from!,
        toWarehouseId: _to!,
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

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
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
          Text('Nuevo traspaso', style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _from,
            decoration: const InputDecoration(labelText: 'Origen'),
            items: [
              for (final warehouse in warehouses)
                DropdownMenuItem(
                  value: warehouse.id,
                  child: Text(warehouse.name),
                ),
            ],
            onChanged: (value) => setState(() => _from = value),
          ),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _to,
            decoration: const InputDecoration(labelText: 'Destino'),
            items: [
              for (final warehouse in warehouses)
                DropdownMenuItem(
                  value: warehouse.id,
                  child: Text(warehouse.name),
                ),
            ],
            onChanged: (value) => setState(() => _to = value),
          ),
          for (var index = 0; index < _lines.length; index++)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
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
                        width: 100,
                        child: TextFormField(
                          initialValue: '${_lines[index]['quantity']}',
                          decoration: const InputDecoration(labelText: 'Cant.'),
                          onChanged: (value) => _lines[index]['quantity'] = value,
                        ),
                      ),
                    ],
                  ),
                  if (_lines[index]['product'] != null &&
                      products
                          .firstWhere((product) => product.id == _lines[index]['product'])
                          .trackSerials) ...[
                    const SizedBox(height: 8),
                    TextFormField(
                      initialValue: '${_lines[index]['serials']}',
                      maxLines: 3,
                      decoration: const InputDecoration(
                        labelText: 'Series (una por línea)',
                        helperText: 'Registra una serie por unidad',
                      ),
                      onChanged: (value) => _lines[index]['serials'] = value,
                    ),
                  ],
                ],
              ),
            ),
          TextButton(
            onPressed: () => setState(
              () => _lines.add({'product': null, 'quantity': '1', 'serials': ''}),
            ),
            child: const Text('Agregar línea'),
          ),
          TextField(
            controller: _notes,
            decoration: const InputDecoration(labelText: 'Notas'),
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _saving ? null : _submit,
            child: Text(_saving ? 'Guardando…' : 'Crear traspaso'),
          ),
        ],
      ),
    );
  }
}
