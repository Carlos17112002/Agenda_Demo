import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/api_client.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class ForgotPasswordDialog extends StatefulWidget {
  const ForgotPasswordDialog({
    super.key,
    required this.baseUrl,
    this.initialEmail = '',
  });

  final String baseUrl;
  final String initialEmail;

  @override
  State<ForgotPasswordDialog> createState() => _ForgotPasswordDialogState();
}

class _ForgotPasswordDialogState extends State<ForgotPasswordDialog> {
  final _formKey = GlobalKey<FormState>();
  late final _email = TextEditingController(text: widget.initialEmail.trim());
  bool _sending = false;
  bool _sent = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_sending || !_formKey.currentState!.validate()) return;
    setState(() {
      _sending = true;
      _error = null;
    });
    String? error;
    try {
      await context.read<AppState>().requestPasswordReset(
        baseUrl: widget.baseUrl,
        email: _email.text,
      );
    } on ApiException catch (exception) {
      error = exception.message;
    }
    if (!mounted) return;
    setState(() {
      _sending = false;
      _sent = error == null;
      _error = error;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_sent) {
      return AlertDialog(
        title: const Text('Revisa tu correo'),
        content: Text(
          'Si ${_email.text.trim()} tiene una cuenta, te enviamos un enlace '
          'para elegir una contraseña nueva. Vence en una hora.\n\n'
          'Si no lo ves, busca en la carpeta de spam.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Entendido'),
          ),
        ],
      );
    }
    return AlertDialog(
      scrollable: true,
      title: const Text('Recuperar contraseña'),
      content: Form(
        key: _formKey,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Te enviaremos un enlace para elegir una contraseña nueva.',
            ),
            const SizedBox(height: 16),
            if (_error != null) ...[
              ErrorNote(_error!),
              const SizedBox(height: 16),
            ],
            TextFormField(
              controller: _email,
              keyboardType: TextInputType.emailAddress,
              autofillHints: const [AutofillHints.email],
              onFieldSubmitted: (_) => _submit(),
              decoration: const InputDecoration(labelText: 'Correo'),
              validator: (value) => (value == null || !value.contains('@'))
                  ? 'Ingresa un correo válido'
                  : null,
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _sending ? null : () => Navigator.of(context).pop(),
          child: const Text('Cancelar'),
        ),
        TextButton(
          onPressed: _sending ? null : _submit,
          child: Text(_sending ? 'Enviando…' : 'Enviar enlace'),
        ),
      ],
    );
  }
}
