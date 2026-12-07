import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'agenda_screen.dart';
import 'customers_screen.dart';
import 'inventory_screen.dart';
import 'notifications_screen.dart';
import 'profile_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final unread = app.unreadCount;
    final primary = Theme.of(context).colorScheme.primary;
    final pages = <Widget>[const AgendaScreen()];
    final destinations = <NavigationDestination>[
      const NavigationDestination(
        icon: Icon(Icons.calendar_month_outlined),
        selectedIcon: Icon(Icons.calendar_month_rounded),
        label: 'Agenda',
      ),
    ];
    if (app.can('customers.read')) {
      pages.add(const CustomersScreen());
      destinations.add(const NavigationDestination(
        icon: Icon(Icons.people_outline_rounded),
        selectedIcon: Icon(Icons.people_rounded),
        label: 'Clientes',
      ));
    }
    pages.add(const InventoryScreen());
    destinations.add(const NavigationDestination(
      icon: Icon(Icons.inventory_2_outlined),
      selectedIcon: Icon(Icons.inventory_2_rounded),
      label: 'Inventario',
    ));
    pages.add(const NotificationsScreen());
    destinations.add(NavigationDestination(
      icon: Badge(
        isLabelVisible: unread > 0,
        label: Text(unread > 99 ? '99+' : '$unread'),
        backgroundColor: primary,
        child: const Icon(Icons.notifications_none_rounded),
      ),
      selectedIcon: Badge(
        isLabelVisible: unread > 0,
        label: Text(unread > 99 ? '99+' : '$unread'),
        backgroundColor: primary,
        child: const Icon(Icons.notifications_rounded),
      ),
      label: 'Alertas',
    ));
    pages.add(const ProfileScreen());
    destinations.add(const NavigationDestination(
      icon: Icon(Icons.person_outline_rounded),
      selectedIcon: Icon(Icons.person_rounded),
      label: 'Perfil',
    ));
    final selectedIndex = _index.clamp(0, pages.length - 1).toInt();
    return Scaffold(
      body: IndexedStack(
        index: selectedIndex,
        children: pages,
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: selectedIndex,
        onDestinationSelected: (value) => setState(() => _index = value),
        destinations: destinations,
      ),
    );
  }
}
