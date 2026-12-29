import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:provider/provider.dart';

import '../data/api_client.dart';
import '../data/local_store.dart';
import '../data/models.dart';
import '../data/outbox.dart';
import '../data/session_store.dart';

enum AppStatus { loading, loggedOut, chooseCompany, ready, failure }

class AppState extends ChangeNotifier {
  AppState({ApiClient? api, LocalStore? store, SessionStore? sessions})
    : api = api ?? ApiClient(),
      _storeOverride = store,
      sessions = sessions ?? SessionStore() {
    if (_storeOverride != null) {
      this.store = _storeOverride;
      outbox = Outbox(this.store);
    }
  }

  final ApiClient api;
  final SessionStore sessions;
  final LocalStore? _storeOverride;
  late LocalStore store;
  late Outbox outbox;
  bool _storeReady = false;

  AppStatus status = AppStatus.loading;
  String? errorMessage;
  Bootstrap? bootstrap;
  List<Map<String, dynamic>> companies = [];
  List<NotificationRecord> notifications = [];
  List<SupplierRecord> suppliers = [];
  List<PurchaseRecord> purchases = [];
  List<TransferRecord> transfers = [];
  bool purchasingBusy = false;
  String? purchasingError;
  List<OutboxItem> outboxItems = [];
  int unreadCount = 0;
  bool busy = false;
  bool offline = false;
  bool isSaasAdmin = false;
  List<PlanOption> plans = [];
  String? syncMessage;
  DateTime? lastSync;
  String? activeCompanyId;

  final Map<String, List<Map<String, dynamic>>> _cache = {};

  bool get isReady => status == AppStatus.ready;
  bool get hasSession => api.hasSession;
  int get conflictCount => outboxItems.where((item) => !item.pending).length;

  List<Map<String, dynamic>> cached(String resource) =>
      _cache[resource] ?? const [];

  bool can(String permission) =>
      bootstrap?.permissions.contains(permission) ?? false;

  bool moduleEnabled(String module) =>
      bootstrap?.moduleEnabled(module) ?? false;

  List<BookingRecord> get bookings {
    final parsed = cached('bookings')
        .map(BookingRecord.new)
        .where((booking) => booking.startAt != null)
        .toList();
    parsed.sort((a, b) => a.startAt!.compareTo(b.startAt!));
    return parsed;
  }

  List<ProductRecord> get products =>
      cached('products')
          .map(ProductRecord.new)
          .where((product) => product.active)
          .toList();

  List<ProductVariantRecord> get productVariants =>
      cached('product_variants')
          .map(ProductVariantRecord.new)
          .where((variant) => variant.active)
          .toList();

  List<ProductVariantRecord> variantsFor(String productId) =>
      productVariants.where((variant) => variant.productId == productId).toList();

  List<WarehouseRecord> get warehouses =>
      cached('warehouses')
          .map(WarehouseRecord.new)
          .where((warehouse) => warehouse.active)
          .toList();

  List<ServiceRecord> get services =>
      cached('services')
          .map(ServiceRecord.new)
          .where((service) => service.active)
          .toList();

  List<WorkerRecord> get workers =>
      cached('workers')
          .map(WorkerRecord.new)
          .where((worker) => worker.active)
          .toList();

  List<CustomerRecord> get allCustomers =>
      cached('customers').map(CustomerRecord.new).toList();

  List<CustomerRecord> get customers =>
      allCustomers.where((customer) => customer.active).toList();

  List<StockRow> get stockRows {
    final byId = {for (final product in products) product.id: product};
    return cached('stock').map((raw) {
      final productId = '${raw['product']}';
      return StockRow(raw, byId[productId]);
    }).toList();
  }

  double stockFor(String productId) {
    return cached('stock')
        .where((row) => '${row['product']}' == productId)
        .fold<double>(
          0,
          (sum, row) => sum + (double.tryParse('${row['quantity']}') ?? 0),
        );
  }

  List<BatchRecord> get batches =>
      cached('batches').map(BatchRecord.new).toList();

  List<SerialRecord> get serials =>
      cached('serials').map(SerialRecord.new).toList();

  List<BatchRecord> batchesExpiring(int days) {
    final limit = DateTime.now().add(Duration(days: days));
    return batches
        .where(
          (batch) =>
              !batch.isExpired &&
              batch.expiresOn != null &&
              !batch.expiresOn!.isAfter(limit),
        )
        .toList();
  }

  List<BatchRecord> get batchesExpired =>
      batches.where((batch) => batch.isExpired).toList();

  Future<List<SerialRecord>> searchSerials(String q) async {
    final rows = await api.getList(
      '/api/v1/inventory/serials/',
      query: {'q': q},
    );
    return rows.map(SerialRecord.new).toList();
  }

  Future<void> bootstrapApp() async {
    if (!_storeReady) {
      if (_storeOverride == null) {
        store = await LocalStore.open();
      } else {
        store = _storeOverride;
      }
      outbox = Outbox(store);
      _storeReady = true;
    }
    final snapshot = await sessions.load();
    if (snapshot == null) {
      activeCompanyId = null;
      outbox.companyId = null;
      _cache.clear();
      outboxItems = [];
      status = AppStatus.loggedOut;
      notifyListeners();
      return;
    }
    api
      ..baseUrl = snapshot.baseUrl
      ..accessToken = snapshot.accessToken
      ..refreshToken = snapshot.refreshToken
      ..tenantContextId = snapshot.contextId;
    isSaasAdmin = snapshot.isSaasAdmin;
    activeCompanyId = snapshot.companyId;
    outbox.companyId = snapshot.companyId;
    await _loadCachedData();
    final cachedBootstrap = snapshot.companyId == null
        ? null
        : await store.readMeta(_bootstrapKey(snapshot.companyId!));
    if (cachedBootstrap != null) {
      bootstrap = Bootstrap.fromJson(cachedBootstrap);
      isSaasAdmin = bootstrap!.isSaasAdmin;
      status = AppStatus.ready;
      notifyListeners();
    }
    try {
      if (!await _establishContext(snapshot.companyId, snapshot.companyName)) {
        offline = false;
        syncMessage = null;
        notifyListeners();
        return;
      }
      await _loadBootstrap();
      await _refreshOnline();
    } on ApiException catch (error) {
      if (cachedBootstrap != null) {
        offline = true;
        syncMessage = 'Sin conexión: mostrando datos guardados.';
        status = AppStatus.ready;
      } else if (error.unauthorized) {
        await _clearSession();
      } else {
        errorMessage = error.message;
        status = AppStatus.failure;
      }
    }
    notifyListeners();
  }

  Future<void> login({
    required String baseUrl,
    required String email,
    required String password,
  }) async {
    _startBusy();
    try {
      api.baseUrl = baseUrl;
      final loginData = await api.login(email, password);
      final user = loginData['user'];
      isSaasAdmin = user is Map && user['is_saas_admin'] == true;
      companies = await api.getList('/api/v1/companies/mine/');
      if (companies.isEmpty) {
        throw ApiException(403, 'La cuenta no tiene empresas activas.');
      }
      await _saveSession();
      if (companies.length == 1) {
        await selectCompany(companies.first);
      } else {
        await _setCompanyScope(null);
        status = AppStatus.chooseCompany;
      }
    } on ApiException catch (error) {
      errorMessage = error.message;
      status = AppStatus.loggedOut;
    } finally {
      _stopBusy();
    }
  }

  /// Pide el correo con el enlace para elegir otra contraseña en el panel web.
  Future<void> requestPasswordReset({
    required String baseUrl,
    required String email,
  }) async {
    api.baseUrl = baseUrl;
    await api.postMap(
      '/api/v1/auth/password-reset/',
      body: {'email': email.trim()},
      authenticated: false,
    );
  }

  Future<void> selectCompany(Map<String, dynamic> company) async {
    final companyId = '${company['id']}';
    final companyName = '${company['name'] ?? 'Empresa'}';
    _startBusy();
    try {
      if (!await _establishContext(companyId, companyName)) return;
      await _loadBootstrap();
      await _refreshOnline();
    } on ApiException catch (error) {
      errorMessage = error.message;
      status = AppStatus.failure;
    } finally {
      _stopBusy();
    }
  }

  Future<void> switchCompany() async {
    if (companies.isEmpty) return;
    status = AppStatus.chooseCompany;
    notifyListeners();
  }

  Future<bool> updateBranding({
    required String displayName,
    required String slug,
    required String primaryColor,
    required String secondaryColor,
    required bool darkMode,
  }) async {
    _startBusy();
    try {
      await api.patchMap(
        '/api/v1/company/branding/',
        body: {
          'display_name': displayName,
          'slug': slug,
          'primary_color': primaryColor,
          'secondary_color': secondaryColor,
          'theme_mode': darkMode ? 'dark' : 'light',
        },
      );
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      return false;
    } finally {
      _stopBusy();
    }
  }

  Future<bool> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    _startBusy();
    try {
      final data = await api.postMap(
        '/api/v1/auth/password/change/',
        body: {
          'current_password': currentPassword,
          'new_password': newPassword,
        },
      );
      final access = data['access']?.toString();
      final refresh = data['refresh']?.toString();
      if (access == null || refresh == null) {
        throw ApiException(
          500,
          'El servidor no devolvió las credenciales nuevas.',
        );
      }
      api
        ..accessToken = access
        ..refreshToken = refresh;
      await sessions.save(
        SessionSnapshot(
          baseUrl: api.baseUrl,
          accessToken: access,
          refreshToken: refresh,
          contextId: api.tenantContextId,
          companyId: activeCompanyId,
          companyName: bootstrap?.companyName,
          isSaasAdmin: isSaasAdmin,
        ),
      );
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      return false;
    } finally {
      _stopBusy();
    }
  }

  Future<bool> acceptLegal() async {
    try {
      await api.postMap('/api/v1/legal/accept/');
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return false;
    }
  }

  Future<void> loadPlans() async {
    try {
      final data = await api.getList('/api/v1/plans/');
      plans = data.map(PlanOption.fromJson).toList();
      notifyListeners();
    } on ApiException catch (error) {      errorMessage = error.message;
      notifyListeners();
    }
  }

  Future<CompanyCreationResult?> createCompany({
    required String companyName,
    required String slug,
    required String email,
    String firstName = '',
    String? planCode,
    int? trialDays,
  }) async {
    _startBusy();
    try {
      final data = await api.postMap(
        '/api/v1/saas/companies/',
        body: {
          'company_name': companyName,
          'slug': slug,
          'email': email,
          'first_name': firstName,
          'plan': ?planCode,
          'trial_days': ?trialDays,
        },
      );
      return CompanyCreationResult.fromJson(data);
    } on ApiException catch (error) {
      errorMessage = error.message;
      return null;
    } finally {
      _stopBusy();
    }
  }

  Future<bool> uploadLogo({
    required List<int> bytes,
    required String filename,
  }) async {
    _startBusy();
    try {
      await api.postMultipart(
        '/api/v1/company/branding/logo/',
        field: 'logo',
        bytes: bytes,
        filename: filename,
      );
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      return false;
    } finally {
      _stopBusy();
    }
  }

  Future<bool> removeLogo() async {
    _startBusy();
    try {
      await api.deleteMap('/api/v1/company/branding/logo/');
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      return false;
    } finally {
      _stopBusy();
    }
  }

  Future<bool> _establishContext(String? companyId, String? companyName) async {
    if (companyId == null || companyId.isEmpty) {
      if (companies.isEmpty) {
        companies = await api.getList('/api/v1/companies/mine/');
      }
      if (companies.length == 1) {
        companyId = '${companies.first['id']}';
        companyName = '${companies.first['name']}';
      } else {
        status = AppStatus.chooseCompany;
        await _setCompanyScope(null);
        return false;
      }
    }
    final shouldCreate =
        api.tenantContextId == null ||
        companyId != activeCompanyId ||
        !await _contextStillValid();
    if (!shouldCreate) return true;
    try {
      await _createContext(companyId, companyName);
      return true;
    } on ApiException catch (error) {
      if (error.statusCode != 400 &&
          error.statusCode != 403 &&
          error.statusCode != 404) {
        rethrow;
      }
    }
    // La empresa guardada ya no existe o dejó de estar accesible.
    api.tenantContextId = null;
    activeCompanyId = null;
    await _saveSession();
    companies = await api.getList('/api/v1/companies/mine/');
    if (companies.length == 1) {
      await _createContext(
        '${companies.first['id']}',
        '${companies.first['name']}',
      );
      return true;
    }
    status = AppStatus.chooseCompany;
    await _setCompanyScope(null);
    return false;
  }

  Future<void> _createContext(String companyId, String? companyName) async {
    final created = await api.postMap(
      '/api/v1/tenant-contexts/',
      body: {'company': companyId},
    );
    api.tenantContextId = created['id']?.toString();
    if (api.tenantContextId == null) {
      throw ApiException(400, 'No se pudo crear el contexto de empresa.');
    }
    await _saveSession(
      contextId: api.tenantContextId,
      companyId: companyId,
      companyName: companyName,
    );
    await _setCompanyScope(companyId);
  }

  Future<void> _saveSession({
    String? contextId,
    String? companyId,
    String? companyName,
  }) {
    return sessions.save(
      SessionSnapshot(
        baseUrl: api.baseUrl,
        accessToken: api.accessToken!,
        refreshToken: api.refreshToken!,
        contextId: contextId,
        companyId: companyId,
        companyName: companyName,
        isSaasAdmin: isSaasAdmin,
      ),
    );
  }

  Future<void> _setCompanyScope(String? companyId) async {
    activeCompanyId = companyId;
    outbox.companyId = companyId;
    _resetPurchasingState();
    if (companyId == null) api.tenantContextId = null;
    await _loadCachedData();
  }

  void _resetPurchasingState() {
    suppliers = [];
    purchases = [];
    transfers = [];
    purchasingBusy = false;
    purchasingError = null;
  }

  static String _bootstrapKey(String companyId) => 'bootstrap:$companyId';

  Future<bool> _contextStillValid() async {
    if (api.tenantContextId == null) return false;
    try {
      await api.getMap('/api/v1/mobile/bootstrap/');
      return true;
    } on ApiException catch (error) {
      return !error.unauthorized;
    }
  }

  Future<void> _loadBootstrap() async {
    final data = await api.getMap('/api/v1/mobile/bootstrap/');
    bootstrap = Bootstrap.fromJson(data);
    isSaasAdmin = bootstrap!.isSaasAdmin;
    if (bootstrap!.companies.isNotEmpty) companies = bootstrap!.companies;
    if (activeCompanyId != null) {
      await store.saveMeta(_bootstrapKey(activeCompanyId!), data);
    }
    offline = false;
    status = AppStatus.ready;
    notifyListeners();
  }

  Future<void> _refreshOnline() async {
    try {
      await registerDevice();
    } on ApiException {
      // el registro de push no bloquea el arranque
    }
    await refreshAll(silent: true);
  }

  Future<void> refreshAll({bool silent = false}) async {
    if (status != AppStatus.ready) return;
    if (!silent) _startBusy();
    syncMessage = null;
    try {
      final report = await flushOutbox();
      if (report.hasError) {
        syncMessage = 'Cambios en cola: ${report.error}';
      }
      await syncAll();
      await loadNotifications();
      await _loadCachedData();
      lastSync = DateTime.now();
      offline = false;
    } on ApiException catch (error) {
      offline = true;
      syncMessage = error.offline
          ? 'Sin conexión: los cambios quedan en la cola local.'
          : error.message;
    } finally {
      if (!silent) _stopBusy();
    }
  }

  Future<String?> billingCheckout() async {
    try {
      final data = await api.postMap('/api/v1/billing/payment-method/checkout/');
      return data['checkout_url']?.toString();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return null;
    }
  }

  Future<void> refreshBilling() async {
    try {
      await _loadBootstrap();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
    }
  }

  Future<void> cancelBilling() async {
    try {
      await api.postMap('/api/v1/billing/payment-method/cancel/');
      await _loadBootstrap();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
    }
  }

  Future<void> syncAll() async {
    final resources = bootstrap?.syncResources ?? const <String>[];
    for (final resource in resources) {
      await syncResource(resource);
    }
  }

  static const _syncOverlap = Duration(minutes: 5);
  static const _fullSyncInterval = Duration(hours: 24);

  static String _fullSyncKey(String companyId, String resource) =>
      'full_sync:$companyId:$resource';

  /// Trae solo los cambios desde el último cursor. Una vez al día recarga todo
  /// para quitar registros borrados y refrescar datos derivados.
  Future<void> syncResource(String resource) async {
    final companyId = activeCompanyId;
    if (companyId == null) return;
    final startedAt = DateTime.now();
    final cached = await store.readCache(resource, companyId: companyId);
    final fullSyncKey = _fullSyncKey(companyId, resource);
    final lastFull = DateTime.tryParse(
      '${(await store.readMeta(fullSyncKey))?['at']}',
    );
    final cursor = DateTime.tryParse(cached.cursor ?? '');
    final incremental =
        cursor != null &&
        lastFull != null &&
        startedAt.difference(lastFull).abs() < _fullSyncInterval;

    var path = '/api/v1/mobile/sync/$resource/';
    // El margen cubre cambios confirmados tarde o con la misma marca de tiempo.
    var query = incremental
        ? {'since': cursor.toUtc().subtract(_syncOverlap).toIso8601String()}
        : <String, String>{};
    String? nextSince;
    final items = <Map<String, dynamic>>[];
    final visited = <String>{};
    while (true) {
      final data = await api.getMap(path, query: query);
      final results = data['results'];
      if (results is List) {
        items.addAll(
          results.whereType<Map>().map(
            (item) => item.map((key, value) => MapEntry('$key', value)),
          ),
        );
      }
      nextSince = data['next_since']?.toString() ?? nextSince;
      final next = data['next']?.toString();
      if (next == null || next.isEmpty || !visited.add(next)) break;
      final nextUri = Uri.tryParse(next);
      if (nextUri == null) break;
      path = nextUri.path;
      query = nextUri.queryParameters;
    }

    if (incremental) {
      final latest = DateTime.tryParse(nextSince ?? '');
      await store.mergeCache(
        resource,
        items,
        companyId: companyId,
        cursor: latest != null && latest.isAfter(cursor) ? nextSince : null,
      );
    } else {
      await store.replaceCache(
        resource,
        items,
        companyId: companyId,
        cursor: nextSince,
      );
      await store.saveMeta(fullSyncKey, {'at': startedAt.toIso8601String()});
    }
    await _loadCachedData();
  }

  Future<void> saveCustomer({String? id, required Map<String, dynamic> data}) async {
    if (!can('customers.write')) {
      throw ApiException(403, 'No tienes permiso para editar clientes.');
    }
    if (activeCompanyId == null) {
      throw ApiException(400, 'Selecciona una empresa antes de guardar clientes.');
    }
    _startBusy();
    try {
      if (id == null) {
        await api.postMap('/api/v1/customers/', body: data);
      } else {
        await api.patchMap('/api/v1/customers/$id/', body: data);
      }
      await syncResource('customers');
    } finally {
      _stopBusy();
    }
  }

  Future<void> setCustomerActive(String id, bool active) async {
    if (!can('customers.write')) {
      throw ApiException(403, 'No tienes permiso para editar clientes.');
    }
    _startBusy();
    try {
      await api.patchMap('/api/v1/customers/$id/', body: {'active': active});
      await syncResource('customers');
    } finally {
      _stopBusy();
    }
  }

  Future<void> _loadCachedData() async {
    final companyId = activeCompanyId;
    if (companyId == null) {
      _cache.clear();
    } else {
      for (final resource in const [
        'bookings',
        'services',
        'workers',
        'customers',
        'products',
        'warehouses',
        'stock',
        'batches',
        'serials',
        'branches',
      ]) {
        final snapshot = await store.readCache(resource, companyId: companyId);
        _cache[resource] = snapshot.items;
      }
    }
    outboxItems = await outbox.all();
    notifyListeners();
  }

  Future<void> queueOperation(String type, Map<String, dynamic> payload) async {
    await outbox.enqueue(type, payload);
    outboxItems = await outbox.all();
    notifyListeners();
    final report = await flushOutbox();
    if (report.hasError) {
      syncMessage = 'Guardado localmente: ${report.error}';
    } else {
      await syncAll();
      await _loadCachedData();
    }
    notifyListeners();
  }

  Future<FlushReport> flushOutbox() async {
    final report = await outbox.flush((pending) async {
      final operations = pending
          .map(
            (item) => {
              'client_id': item.clientId,
              'type': item.type,
              'payload': item.payload,
            },
          )
          .toList();
      final data = await api.postMap(
        '/api/v1/mobile/operations/',
        body: {'operations': operations},
      );
      final results = data['results'];
      if (results is! List) return const [];
      return results
          .whereType<Map>()
          .map((item) => item.map((key, value) => MapEntry('$key', value)))
          .toList();
    });
    outboxItems = await outbox.all();
    notifyListeners();
    return report;
  }

  Future<void> discardOutbox(String clientId) async {
    await outbox.discard(clientId);
    outboxItems = await outbox.all();
    notifyListeners();
  }

  Future<void> retryOutbox(String clientId) async {
    if (!await outbox.retry(clientId)) return;
    outboxItems = await outbox.all();
    notifyListeners();
    final report = await flushOutbox();
    if (report.hasError) {
      syncMessage = 'Guardado localmente: ${report.error}';
      notifyListeners();
      return;
    }
    await syncAll();
    await _loadCachedData();
  }

  Future<void> loadNotifications() async {
    final data = await api.getMap('/api/v1/mobile/notifications/');
    final results = data['results'];
    notifications = results is List
        ? results
              .whereType<Map>()
              .map(
                (item) => NotificationRecord(
                  item.map((key, value) => MapEntry('$key', value)),
                ),
              )
              .toList()
        : [];
    unreadCount = int.tryParse('${data['unread_count']}') ?? 0;
    notifyListeners();
  }

  Future<void> markNotificationRead(String id) async {
    await api.postMap('/api/v1/mobile/notifications/$id/read/');
    await loadNotifications();
  }

  Future<void> markAllNotificationsRead() async {
    await api.postMap('/api/v1/mobile/notifications/read-all/');
    await loadNotifications();
  }

  Future<void> registerDevice() async {
    final installationId = await store.installationId();
    final platform = kIsWeb
        ? 'web'
        : switch (defaultTargetPlatform) {
            TargetPlatform.android => 'android',
            TargetPlatform.iOS => 'ios',
            _ => 'other',
          };
    await api.postMap(
      '/api/v1/mobile/devices/',
      body: {
        'installation_id': installationId,
        'platform': platform,
        'app_version': '1.0.2',
        'locale': 'es-CL',
      },
    );
  }

  Future<void> logout() async {
    _startBusy();
    try {
      final companyId = activeCompanyId;
      await sessions.clear();
      await store.removeMeta('bootstrap');
      if (companyId != null) {
        await store.removeMeta(_bootstrapKey(companyId));
      }
    } finally {
      _clearLocalState();
      _stopBusy();
    }
  }

  Future<void> _clearSession() async {
    await sessions.clear();
    _clearLocalState();
  }

  void _clearLocalState() {
    api
      ..accessToken = null
      ..refreshToken = null
      ..tenantContextId = null;
    bootstrap = null;
    notifications = [];
    _resetPurchasingState();
    unreadCount = 0;
    outboxItems = [];
    _cache.clear();
    activeCompanyId = null;
    outbox.companyId = null;
    offline = false;
    isSaasAdmin = false;
    syncMessage = null;
    errorMessage = null;
    status = AppStatus.loggedOut;
    notifyListeners();
  }

  void _startBusy() {
    busy = true;
    errorMessage = null;
    notifyListeners();
  }

  void _stopBusy() {
    busy = false;
    notifyListeners();
  }

  Future<void> loadPurchasingData() async {
    purchasingBusy = true;
    purchasingError = null;
    notifyListeners();
    try {
      final purchaseRows = await api.getList(
        '/api/v1/purchases/',
        query: const {'page_size': '100'},
      );
      final transferRows = await api.getList(
        '/api/v1/inventory/transfers/',
        query: const {'page_size': '100'},
      );
      final supplierRows = await api.getList(
        '/api/v1/inventory/suppliers/',
        query: const {'page_size': '100'},
      );
      purchases = purchaseRows.map(PurchaseRecord.new).toList();
      transfers = transferRows.map(TransferRecord.new).toList();
      suppliers = supplierRows
          .map(SupplierRecord.new)
          .where((supplier) => '${supplier.raw['active'] ?? true}' != 'false')
          .toList();
    } catch (error) {
      purchasingError = '$error';
    } finally {
      purchasingBusy = false;
      notifyListeners();
    }
  }

  Future<void> createPurchase({
    required String supplierId,
    required String warehouseId,
    String? dueDate,
    String notes = '',
    required List<Map<String, dynamic>> lines,
  }) async {
    await api.postMap('/api/v1/purchases/', body: {
      'supplier': supplierId,
      'warehouse': warehouseId,
      if (dueDate != null && dueDate.isNotEmpty) 'due_date': dueDate,
      'notes': notes,
      'lines': lines,
    });
    await loadPurchasingData();
  }

  Future<void> submitPurchase(String id) async {
    await api.postMap('/api/v1/purchases/$id/submit/');
    await loadPurchasingData();
  }

  Future<void> receivePurchase(
    String id,
    List<Map<String, dynamic>> lines,
  ) async {
    await api.postMap('/api/v1/purchases/$id/receive/', body: {
      'lines': lines,
    });
    await loadPurchasingData();
  }

  Future<void> payPurchase(
    String id, {
    required String amount,
    required String method,
    String reference = '',
  }) async {
    await api.postMap('/api/v1/purchases/$id/payments/', body: {
      'amount': amount,
      'method': method,
      'reference': reference,
    });
    await loadPurchasingData();
  }

  Future<void> cancelPurchase(String id, String reason) async {
    await api.postMap('/api/v1/purchases/$id/cancel/', body: {
      'reason': reason,
    });
    await loadPurchasingData();
  }

  Future<void> createTransfer({
    required String fromWarehouseId,
    required String toWarehouseId,
    String notes = '',
    required List<Map<String, dynamic>> lines,
  }) async {
    await api.postMap('/api/v1/inventory/transfers/', body: {
      'from_warehouse': fromWarehouseId,
      'to_warehouse': toWarehouseId,
      'notes': notes,
      'lines': lines,
    });
    await loadPurchasingData();
  }

  Future<void> transferAction(String id, String action) async {
    await api.postMap('/api/v1/inventory/transfers/$id/$action/');
    await loadPurchasingData();
  }

  Future<void> receiveTransfer(
    String id, {
    List<Map<String, dynamic>> lines = const [],
    String reason = '',
  }) async {
    await api.postMap('/api/v1/inventory/transfers/$id/receive/', body: {
      if (lines.isNotEmpty) 'lines': lines,
      if (reason.isNotEmpty) 'reason': reason,
    });
    await loadPurchasingData();
  }

  Future<void> cancelTransfer(String id, String reason) async {
    await api.postMap('/api/v1/inventory/transfers/$id/cancel/', body: {
      'reason': reason,
    });
    await loadPurchasingData();
  }
}

extension AppStateProvider on BuildContext {
  AppState get app => read<AppState>();
}
