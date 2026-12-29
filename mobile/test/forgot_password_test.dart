import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/session_store.dart';
import 'package:agenda_mobile/screens/login_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

class _ResetApi extends ApiClient {
  _ResetApi({this.error}) : super(baseUrl: 'http://fake');

  ApiException? error;
  final List<Map<String, dynamic>> posted = [];

  @override
  Future<Map<String, dynamic>> postMap(
    String path, {
    Object? body,
    bool authenticated = true,
  }) async {
    posted.add({'path': path, 'body': body, 'authenticated': authenticated});
    if (error != null) throw error!;
    return const {};
  }
}

Future<void> _openDialog(WidgetTester tester, _ResetApi api) async {
  final store = await LocalStore.memory();
  await tester.pumpWidget(
    ChangeNotifierProvider(
      create: (_) => AppState(api: api, store: store, sessions: SessionStore()),
      child: MaterialApp(theme: buildAgendaTheme(), home: const LoginScreen()),
    ),
  );
  await tester.enterText(
    find.widgetWithText(TextFormField, 'Correo'),
    'ana@example.com',
  );
  final link = find.text('¿Olvidaste tu contraseña?');
  await tester.ensureVisible(link);
  await tester.tap(link);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('envía el enlace al correo ya escrito', (tester) async {
    final api = _ResetApi();
    await _openDialog(tester, api);
    await tester.tap(find.text('Enviar enlace'));
    await tester.pumpAndSettle();

    expect(find.text('Revisa tu correo'), findsOneWidget);
    expect(find.textContaining('Si ana@example.com tiene una cuenta'), findsOneWidget);
    expect(api.posted.single, {
      'path': '/api/v1/auth/password-reset/',
      'body': {'email': 'ana@example.com'},
      'authenticated': false,
    });
  });

  testWidgets('muestra el error y permite reintentar', (tester) async {
    final api = _ResetApi(
      error: ApiException(0, 'No se pudo conectar con el servidor.'),
    );
    await _openDialog(tester, api);
    await tester.tap(find.text('Enviar enlace'));
    await tester.pumpAndSettle();
    expect(find.text('No se pudo conectar con el servidor.'), findsOneWidget);

    api.error = null;
    await tester.tap(find.text('Enviar enlace'));
    await tester.pumpAndSettle();
    expect(find.text('Revisa tu correo'), findsOneWidget);
  });
}
