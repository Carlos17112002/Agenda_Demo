import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/theme.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class BillingActivationScreen extends StatefulWidget {
  const BillingActivationScreen({super.key});

  @override
  State<BillingActivationScreen> createState() => _BillingActivationScreenState();
}

class _BillingActivationScreenState extends State<BillingActivationScreen>
    with WidgetsBindingObserver {
  bool _confirming = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      context.read<AppState>().refreshBilling();
    }
  }

  Future<void> _openCheckout() async {
    final app = context.read<AppState>();
    final url = await app.billingCheckout();
    if (!mounted) return;
    if (url == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(app.errorMessage ?? 'No se pudo abrir Mercado Pago.')),
      );
      return;
    }
    final opened = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    if (!mounted) return;
    if (!opened) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No se pudo abrir el navegador.')),
      );
      return;
    }
    setState(() => _confirming = true);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final bootstrap = app.bootstrap;
    final amount = bootstrap?.billingAmount;
    final currency = bootstrap?.billingCurrency;
    final scheme = Theme.of(context).colorScheme;
    final primary = scheme.primary;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  const AppLogo(),
                  const SizedBox(height: 28),
                  Container(
                    width: 64,
                    height: 64,
                    decoration: BoxDecoration(
                      color: primary.withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(18),
                    ),
                    alignment: Alignment.center,
                    child: Icon(
                      Icons.payment_rounded,
                      size: 32,
                      color: primary,
                    ),
                  ),
                  const SizedBox(height: 20),
                  Text(
                    'Activa el cobro de tu plan',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      fontWeight: FontWeight.w800,
                      color: scheme.onSurface,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Para usar ${bootstrap?.companyName ?? 'tu empresa'} en la app '
                    'necesitamos un método de pago. El primer cobro se hará al '
                    'terminar la prueba del plan.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: context.palette.muted,
                      height: 1.5,
                      fontSize: 14,
                    ),
                  ),
                  const SizedBox(height: 22),
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      color: context.palette.surface,
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: primary.withValues(alpha: 0.35)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(
                              Icons.confirmation_number_rounded,
                              size: 18,
                              color: primary,
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                bootstrap?.billingPlanName ?? 'Plan actual',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w800,
                                  fontSize: 16,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          amount == null ? 'Precio pendiente' : '$amount $currency',
                          style: TextStyle(
                            color: primary,
                            fontWeight: FontWeight.w800,
                            fontSize: 18,
                          ),
                        ),
                        if (bootstrap?.nextChargeAt != null) ...[
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Icon(
                                Icons.schedule_rounded,
                                size: 16,
                                color: context.palette.muted,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  'Primer cobro: ${_date(bootstrap!.nextChargeAt!)}',
                                  style: TextStyle(
                                    color: context.palette.muted,
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),
                  FilledButton.icon(
                    onPressed: app.busy ? null : _openCheckout,
                    icon: const Icon(Icons.credit_card_rounded),
                    label: const Text('Registrar método de pago'),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () => app.refreshBilling(),
                    child: const Text('Ya registré mi tarjeta'),
                  ),
                  if (_confirming || app.busy) ...[
                    const SizedBox(height: 14),
                    const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                    const SizedBox(height: 8),
                    const Center(child: Text('Confirmando con Mercado Pago…')),
                  ],
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: () => app.logout(),
                    child: const Text('Cerrar sesión'),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'La página pública de reservas sigue disponible mientras regularizas el cobro.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: context.palette.muted, fontSize: 11),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  String _date(DateTime value) {
    const months = [
      'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
      'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
    ];
    return '${value.day} de ${months[value.month - 1]} de ${value.year}';
  }
}
