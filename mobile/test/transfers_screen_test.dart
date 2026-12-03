import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/transfers_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('muestra el traspaso y su etapa', (tester) async {
    final state = AppState(
      api: ApiClient(baseUrl: 'http://fake'),
      store: await LocalStore.memory(),
    );
    state.transfers = [
      TransferRecord({
        'id': 'tr-1', 'number': 'TR-100', 'from_warehouse_name': 'Central',
        'to_warehouse_name': 'Anexo', 'status': 'dispatched',
        'status_display': 'Despachada', 'lines': <dynamic>[],
      }),
    ];
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(theme: buildAgendaTheme(), home: const TransfersScreen()),
      ),
    );
    expect(find.text('Traspasos'), findsWidgets);
    expect(find.text('TR-100'), findsOneWidget);
    expect(find.text('Despachada'), findsOneWidget);
  });
}
