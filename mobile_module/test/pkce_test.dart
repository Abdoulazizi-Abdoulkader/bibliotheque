import 'dart:math';

import 'package:bibliotheque_uddm/src/auth/pkce.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('vérificateur de 64 caractères de l\'alphabet PKCE', () {
    final v = nouveauVerificateur(Random(1));
    expect(v, hasLength(64));
    expect(RegExp(r'^[A-Za-z0-9\-._~]+$').hasMatch(v), isTrue);
    expect(nouveauVerificateur(), isNot(nouveauVerificateur()));
  });

  test('défi S256 : vecteur de la RFC 7636, annexe B', () {
    expect(defiS256('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'), 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');
    expect(defiS256(nouveauVerificateur()), hasLength(43));
  });
}
