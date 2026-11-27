import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/theme.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class LegalConsentScreen extends StatefulWidget {
  const LegalConsentScreen({super.key});

  @override
  State<LegalConsentScreen> createState() => _LegalConsentScreenState();
}

class _LegalConsentScreenState extends State<LegalConsentScreen> {
  bool _checked = false;
  bool _sending = false;
  String? _error;

  Future<void> _submit() async {
    setState(() {
      _sending = true;
      _error = null;
    });
    final ok = await context.read<AppState>().acceptLegal();
    if (!ok && mounted) {
      setState(() {
        _sending = false;
        _error = 'No pudimos guardar tu aceptación. Inténtalo nuevamente.';
      });
    }
  }

  Future<void> _open(String? url) async {
    final uri = Uri.tryParse(url ?? '');
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    final links = context.watch<AppState>().bootstrap?.legalLinks ?? const {};
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const AppLogo(),
                  const SizedBox(height: 24),
                  const Text(
                    'Antes de continuar',
                    style: TextStyle(fontSize: 24, fontWeight: FontWeight.w900),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    'Necesitamos tu aceptación para usar la agenda de tu empresa.',
                    style: TextStyle(color: palette.muted, height: 1.45),
                  ),
                  const SizedBox(height: 20),
                  CheckboxListTile(
                    value: _checked,
                    onChanged: _sending
                        ? null
                        : (value) => setState(() => _checked = value ?? false),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                    title: const Text(
                      'He leído y acepto los términos de uso y la política de privacidad.',
                    ),
                  ),
                  Wrap(
                    spacing: 12,
                    children: [
                      TextButton(
                        onPressed: () => _open(links['terms']),
                        child: const Text('Términos de uso'),
                      ),
                      TextButton(
                        onPressed: () => _open(links['privacy']),
                        child: const Text('Política de privacidad'),
                      ),
                      TextButton(
                        onPressed: () => _open(links['cookies']),
                        child: const Text('Cookies'),
                      ),
                    ],
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: _checked && !_sending ? _submit : null,
                    child: _sending
                        ? const SizedBox(
                            height: 18,
                            width: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Text('Aceptar y continuar'),
                  ),
                  TextButton(
                    onPressed: () => context.read<AppState>().logout(),
                    child: const Text('Cerrar sesión'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
