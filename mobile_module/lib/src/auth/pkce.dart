import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';

const _alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~';

/// Vérificateur PKCE de 64 caractères (RFC 7636 : 43 à 128).
String nouveauVerificateur([Random? alea]) {
  final r = alea ?? Random.secure();
  return String.fromCharCodes(List.generate(64, (_) => _alphabet.codeUnitAt(r.nextInt(_alphabet.length))));
}

/// `base64url(sha256(vérificateur))` sans `=` final : 43 caractères.
String defiS256(String verificateur) =>
    base64Url.encode(sha256.convert(ascii.encode(verificateur)).bytes).replaceAll('=', '');
