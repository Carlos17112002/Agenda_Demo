import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/api_client.dart';
import '../data/models.dart';
import '../state/app_state.dart';

class CustomersScreen extends StatefulWidget {
  const CustomersScreen({super.key});

  @override
  State<CustomersScreen> createState() => _CustomersScreenState();
}

class _CustomersScreenState extends State<CustomersScreen> {
  final _search = TextEditingController();
  bool _activeOnly = true;

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _editCustomer({CustomerRecord? customer}) async {
    final data = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _CustomerEditorDialog(customer: customer),
    );
    if (data == null || !mounted) return;
    try {
      await context.read<AppState>().saveCustomer(id: customer?.id, data: data);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(customer == null ? 'Cliente creado.' : 'Cliente actualizado.')),
      );
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(error.message)),
      );
    }
  }

  Future<void> _showHistory(CustomerRecord customer) async {
    final app = context.read<AppState>();
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: FutureBuilder<Map<String, dynamic>>(
          future: app.api.getMap('/api/v1/customers/${customer.id}/history/'),
          builder: (context, snapshot) {
            final events = snapshot.data?['events'] is List
                ? (snapshot.data!['events'] as List)
                    .whereType<Map>()
                    .map((row) => row.map((key, value) => MapEntry('$key', value)))
                    .toList()
                : <Map<String, dynamic>>[];
            return SizedBox(
              height: MediaQuery.sizeOf(context).height * 0.72,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Historial de ${customer.name}', style: Theme.of(context).textTheme.titleLarge),
                    const SizedBox(height: 12),
                    if (snapshot.connectionState != ConnectionState.done)
                      const Expanded(child: Center(child: CircularProgressIndicator()))
                    else if (snapshot.hasError)
                      const Expanded(child: Center(child: Text('No se pudo cargar el historial.')))
                    else if (events.isEmpty)
                      const Expanded(child: Center(child: Text('Sin reservas ni ventas visibles.')))
                    else
                      Expanded(
                        child: ListView.separated(
                          itemCount: events.length,
                          separatorBuilder: (_, _) => const Divider(height: 1),
                          itemBuilder: (context, index) {
                            final event = events[index];
                            final date = DateTime.tryParse('${event['occurred_at'] ?? ''}')?.toLocal();
                            final amount = double.tryParse('${event['amount'] ?? ''}') ?? 0;
                            return ListTile(
                              contentPadding: EdgeInsets.zero,
                              title: Text('${event['title'] ?? ''}'),
                              subtitle: Text([
                                if (date != null) '${date.day.toString().padLeft(2, '0')}/${date.month.toString().padLeft(2, '0')}/${date.year}',
                                '${event['detail'] ?? ''}',
                                '${event['branch_name'] ?? ''}',
                                '${event['status_display'] ?? ''}',
                              ].where((part) => part.isNotEmpty).join(' · ')),
                              trailing: Text('\$${amount.toStringAsFixed(0)}'),
                            );
                          },
                        ),
                      ),
                  ],
                ),
              ),
            );
          },
        ),
      ),
    );
  }

  Future<void> _setCustomerActive(CustomerRecord customer) async {
    try {
      await context.read<AppState>().setCustomerActive(customer.id, !customer.active);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(customer.active ? 'Cliente desactivado.' : 'Cliente reactivado.')),
      );
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final query = _search.text.trim().toLowerCase();
    final customers = app.allCustomers.where((customer) {
      if (_activeOnly && !customer.active) return false;
      if (query.isEmpty) return true;
      return [customer.name, customer.email, customer.phone, customer.address, ...customer.tags]
          .any((value) => value.toLowerCase().contains(query));
    }).toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));

    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => context.read<AppState>().refreshAll(),
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverAppBar(
                pinned: true,
                title: const Text('Clientes'),
                actions: [
                  IconButton(
                    tooltip: 'Sincronizar',
                    onPressed: app.busy ? null : () => app.refreshAll(),
                    icon: const Icon(Icons.sync_rounded),
                  ),
                ],
              ),
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                sliver: SliverToBoxAdapter(
                  child: TextField(
                    controller: _search,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search_rounded),
                      hintText: 'Buscar por nombre, correo, teléfono o etiqueta',
                      suffixIcon: _search.text.isEmpty
                          ? null
                          : IconButton(
                              tooltip: 'Limpiar búsqueda',
                              onPressed: () {
                                _search.clear();
                                setState(() {});
                              },
                              icon: const Icon(Icons.close_rounded),
                            ),
                    ),
                  ),
                ),
              ),
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: FilterChip(
                      label: const Text('Solo clientes activos'),
                      selected: _activeOnly,
                      onSelected: (value) => setState(() => _activeOnly = value),
                    ),
                  ),
                ),
              ),
              if (customers.isEmpty)
                SliverFillRemaining(
                  hasScrollBody: false,
                  child: Center(
                    child: Padding(
                      padding: const EdgeInsets.all(28),
                      child: Text(
                        query.isEmpty ? 'Todavía no hay clientes.' : 'No hay clientes que coincidan.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ),
                )
              else
                SliverList(
                  delegate: SliverChildBuilderDelegate((context, index) {
                    final customer = customers[index];
                    final details = <String>[
                      if (customer.email.isNotEmpty) customer.email,
                      if (customer.phone.isNotEmpty) customer.phone,
                      if (customer.address.isNotEmpty) customer.address,
                      if (customer.preferredWorkerName.isNotEmpty)
                        'Habitual: ${customer.preferredWorkerName}',
                      if (customer.tags.isNotEmpty) customer.tags.join(' · '),
                    ];
                    return Column(
                      children: [
                        ListTile(
                          leading: CircleAvatar(
                            child: Text(customer.name.isEmpty ? '?' : customer.name[0].toUpperCase()),
                          ),
                          title: Row(
                            children: [
                              Expanded(child: Text(customer.name)),
                              if (!customer.active)
                                const Chip(label: Text('Inactivo'), visualDensity: VisualDensity.compact),
                            ],
                          ),
                          subtitle: Text(details.isEmpty ? 'Sin datos de contacto' : details.join('\n')),
                          isThreeLine: details.length > 1,
                          onTap: () => _showHistory(customer),
                          trailing: app.can('customers.write')
                              ? Wrap(
                                  spacing: 2,
                                  children: [
                                    IconButton(
                                      tooltip: customer.active ? 'Desactivar ${customer.name}' : 'Reactivar ${customer.name}',
                                      onPressed: app.busy ? null : () => _setCustomerActive(customer),
                                      icon: Icon(customer.active ? Icons.person_off_outlined : Icons.person_add_alt_1_rounded),
                                    ),
                                    IconButton(
                                      tooltip: 'Editar ${customer.name}',
                                      onPressed: app.busy ? null : () => _editCustomer(customer: customer),
                                      icon: const Icon(Icons.edit_outlined),
                                    ),
                                  ],
                                )
                              : null,
                        ),
                        if (index < customers.length - 1)
                          const Divider(height: 1, indent: 72),
                      ],
                    );
                  }, childCount: customers.length),
                ),
            ],
          ),
        ),
      ),
      floatingActionButton: app.can('customers.write')
          ? FloatingActionButton.extended(
              onPressed: app.busy ? null : () => _editCustomer(),
              icon: const Icon(Icons.person_add_alt_1_rounded),
              label: const Text('Nuevo cliente'),
            )
          : null,
    );
  }
}

class _CustomerEditorDialog extends StatefulWidget {
  const _CustomerEditorDialog({this.customer});

  final CustomerRecord? customer;

  @override
  State<_CustomerEditorDialog> createState() => _CustomerEditorDialogState();
}

class _CustomerEditorDialogState extends State<_CustomerEditorDialog> {
  final _formKey = GlobalKey<FormState>();
  late final _firstName = TextEditingController(text: widget.customer?.raw['first_name']?.toString());
  late final _lastName = TextEditingController(text: widget.customer?.raw['last_name']?.toString());
  late final _email = TextEditingController(text: widget.customer?.email);
  late final _phone = TextEditingController(text: widget.customer?.phone);
  late final _document = TextEditingController(text: widget.customer?.raw['document_id']?.toString());
  late final _address = TextEditingController(text: widget.customer?.address);
  late final _birthDate = TextEditingController(text: widget.customer?.birthDate);
  late final _tags = TextEditingController(text: widget.customer?.tags.join(', '));
  late final _notes = TextEditingController(text: widget.customer?.raw['notes']?.toString());
  String? _preferredWorkerId;

  @override
  void initState() {
    super.initState();
    _preferredWorkerId = widget.customer?.raw['preferred_worker']?.toString();
  }

  @override
  void dispose() {
    for (final controller in [_firstName, _lastName, _email, _phone, _document, _address, _birthDate, _tags, _notes]) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _pickBirthDate() async {
    final existing = DateTime.tryParse(_birthDate.text);
    final now = DateTime.now();
    final selected = await showDatePicker(
      context: context,
      initialDate: existing != null && !existing.isAfter(now)
          ? existing
          : DateTime(now.year - 25, now.month, now.day),
      firstDate: DateTime(1900),
      lastDate: now,
    );
    if (selected != null) {
      _birthDate.text = '${selected.year.toString().padLeft(4, '0')}-${selected.month.toString().padLeft(2, '0')}-${selected.day.toString().padLeft(2, '0')}';
    }
  }

  void _submit() {
    if (!_formKey.currentState!.validate()) return;
    final tags = _tags.text.split(',').map((tag) => tag.trim()).where((tag) => tag.isNotEmpty).toList();
    if (tags.length > 20 || tags.any((tag) => tag.length > 40)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Usa hasta 20 etiquetas de 40 caracteres cada una.')),
      );
      return;
    }
    final app = context.read<AppState>();
    Navigator.of(context).pop({
      'first_name': _firstName.text.trim(),
      'last_name': _lastName.text.trim(),
      'email': _email.text.trim(),
      'phone': _phone.text.trim(),
      'document_id': _document.text.trim(),
      'address': _address.text.trim(),
      'birth_date': _birthDate.text.isEmpty ? null : _birthDate.text,
      'tags': tags,
      'notes': _notes.text.trim(),
      if (app.can('workforce.read')) 'preferred_worker': _preferredWorkerId,
    });
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: Text(widget.customer == null ? 'Nuevo cliente' : 'Editar cliente'),
        content: SizedBox(
          width: 480,
          child: Form(
            key: _formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextFormField(
                    controller: _firstName,
                    decoration: const InputDecoration(labelText: 'Nombre'),
                    validator: (value) => (value?.trim().length ?? 0) < 2 ? 'Ingresa al menos 2 caracteres.' : null,
                  ),
                  TextFormField(controller: _lastName, decoration: const InputDecoration(labelText: 'Apellido')),
                  TextFormField(controller: _email, keyboardType: TextInputType.emailAddress, decoration: const InputDecoration(labelText: 'Correo')),
                  TextFormField(controller: _phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Teléfono')),
                  TextFormField(controller: _document, decoration: const InputDecoration(labelText: 'RUT u otro documento')),
                  TextFormField(controller: _address, decoration: const InputDecoration(labelText: 'Dirección')),
                  TextFormField(
                    controller: _birthDate,
                    readOnly: true,
                    onTap: _pickBirthDate,
                    decoration: const InputDecoration(labelText: 'Fecha de nacimiento', suffixIcon: Icon(Icons.calendar_today_rounded)),
                  ),
                  TextFormField(controller: _tags, decoration: const InputDecoration(labelText: 'Etiquetas (separadas por comas)')),
                  if (context.read<AppState>().can('workforce.read'))
                    DropdownButtonFormField<String?>(
                      value: _preferredWorkerId,
                      decoration: const InputDecoration(labelText: 'Profesional habitual'),
                      items: [
                        const DropdownMenuItem<String?>(value: null, child: Text('Sin preferencia')),
                        if (_preferredWorkerId != null &&
                            !context.read<AppState>().workers.any((worker) => worker.id == _preferredWorkerId))
                          DropdownMenuItem<String?>(
                            value: _preferredWorkerId,
                            child: Text(widget.customer?.preferredWorkerName ?? 'Profesional actual'),
                          ),
                        for (final worker in context.read<AppState>().workers)
                          DropdownMenuItem<String?>(value: worker.id, child: Text(worker.name)),
                      ],
                      onChanged: (value) => setState(() => _preferredWorkerId = value),
                    ),
                  TextFormField(controller: _notes, maxLines: 3, decoration: const InputDecoration(labelText: 'Notas internas')),
                ],
              ),
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Cancelar')),
          FilledButton(onPressed: _submit, child: const Text('Guardar')),
        ],
      );
}
