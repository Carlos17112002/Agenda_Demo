import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/theme.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';
import 'legal_consent_screen.dart';

class PrivacyScreen extends StatelessWidget {
  const PrivacyScreen({super.key});

  static const _labels = {
    'terms': 'Términos de uso',
    'privacy': 'Política de privacidad',
    'cookies': 'Política de cookies',
    'refunds': 'Reembolsos',
  };

  Future<void> _open(String? url) async {
    final uri = Uri.tryParse(url ?? '');
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }

  String _statusLabel(Map<String, dynamic> legal) {
    final date = DateTime.tryParse(legal['accepted_at']?.toString() ?? '');
    if (date == null) return 'Pendiente de aceptación.';
    final day = date.day.toString().padLeft(2, '0');
    final month = date.month.toString().padLeft(2, '0');
    return 'Aceptado el $day/$month/${date.year}.';
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final legal = app.bootstrap?.legal ?? const <String, dynamic>{};
    final links = app.bootstrap?.legalLinks ?? const <String, String>{};

    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 40),
          children: [
            const ScreenHeader(
              title: 'Privacidad',
              subtitle: 'Términos, cookies y consentimiento',
            ),
            const SectionLabel('Estado de tu aceptación'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: SurfaceCard(
                child: Text(
                  _statusLabel(legal),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ),
            const SizedBox(height: 12),
            const SectionLabel('Documentos'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: SurfaceCard(
                padding: EdgeInsets.zero,
                child: Material(
                  type: MaterialType.transparency,
                  child: Column(
                    children: [
                      for (final entry in _labels.entries)
                        ListTile(
                          title: Text(entry.value),
                          trailing: const Icon(
                            Icons.open_in_new_rounded,
                            size: 18,
                          ),
                          onTap: () => _open(links[entry.key]),
                        ),
                    ],
                  ),
                ),
              ),
            ),
            const SizedBox(height: 12),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Text(
                'Guardamos en este dispositivo solo tu sesión y, si lo elegiste, el tema. '
                'No usamos cookies de publicidad ni seguimiento.',
                style: TextStyle(color: context.palette.muted, height: 1.45),
              ),
            ),
            const SizedBox(height: 20),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: FilledButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => const LegalConsentScreen(),
                  ),
                ),
                child: const Text('Revisar consentimiento'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
