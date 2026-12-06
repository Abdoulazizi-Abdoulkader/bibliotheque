import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../modeles.dart';

/// Jetons de la bibliothèque, rangés à part de ceux de l'app hôte (clés `bibliotheque_uddm.*`).
class CoffreJetons {
  CoffreJetons([FlutterSecureStorage? stockage]) : stockage = stockage ?? const FlutterSecureStorage();

  final FlutterSecureStorage stockage;

  FlutterSecureStorage get _s => stockage;

  static const _prefixe = 'bibliotheque_uddm.';
  static const _acces = '${_prefixe}access';
  static const _rafraichissement = '${_prefixe}refresh';
  static const _lecteur = '${_prefixe}lecteur';
  static const _verificateur = '${_prefixe}verificateur';
  static const _verificateurLe = '${_prefixe}verificateur_le';
  static const _cles = [_acces, _rafraichissement, _lecteur, _verificateur, _verificateurLe];

  Future<String?> acces() => _s.read(key: _acces);

  Future<String?> rafraichissement() => _s.read(key: _rafraichissement);

  Future<void> enregistrer({required String acces, required String rafraichissement, Lecteur? lecteur}) async {
    await _s.write(key: _acces, value: acces);
    await _s.write(key: _rafraichissement, value: rafraichissement);
    if (lecteur != null) await _s.write(key: _lecteur, value: jsonEncode(lecteur.toJson()));
  }

  Future<Lecteur?> lecteur() async {
    final brut = await _s.read(key: _lecteur);
    return brut == null ? null : Lecteur.fromJson(jsonDecode(brut) as Map<String, dynamic>);
  }

  Future<void> poserVerificateur(String verificateur, DateTime le) async {
    await _s.write(key: _verificateur, value: verificateur);
    await _s.write(key: _verificateurLe, value: le.toIso8601String());
  }

  Future<(String, DateTime)?> verificateur() async {
    final v = await _s.read(key: _verificateur);
    final le = DateTime.tryParse(await _s.read(key: _verificateurLe) ?? '');
    return v == null || le == null ? null : (v, le);
  }

  Future<void> oublierVerificateur() async {
    await _s.delete(key: _verificateur);
    await _s.delete(key: _verificateurLe);
  }

  /// Efface seulement les clés de la bibliothèque.
  Future<void> effacer() async {
    for (final cle in _cles) {
      await _s.delete(key: cle);
    }
  }
}
