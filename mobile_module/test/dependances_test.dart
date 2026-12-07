import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Les deux apps hôtes n'ont ni le même Riverpod (2 et 3) ni le même flutter_secure_storage (9 et 11).
void main() {
  final pubspec = File('pubspec.yaml').readAsLinesSync();

  test('aucune dépendance à Riverpod', () {
    expect(pubspec.where((l) => l.contains('riverpod')), isEmpty);
  });

  test('flutter_secure_storage de 9 à 11', () {
    expect(pubspec.where((l) => l.trim().startsWith('flutter_secure_storage:')).single.trim(),
        'flutter_secure_storage: ">=9.0.0 <12.0.0"');
  });
}
