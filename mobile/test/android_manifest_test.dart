import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

void main() {
  test('la app publicada pide permiso de Internet', () {
    // Flutter solo lo agrega en desarrollo; sin él, el APK final no conecta.
    final manifest = File(
      'android/app/src/main/AndroidManifest.xml',
    ).readAsStringSync();
    expect(manifest, contains('android.permission.INTERNET'));
  });
}
