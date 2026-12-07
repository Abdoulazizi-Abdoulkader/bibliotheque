import 'dart:convert';
import 'dart:io';

/// Réponse de l'API v1 enregistrée dans `test/fixtures/` (vérifiée côté Django par `test_contrat_mobile`).
Map<String, dynamic> fixture(String nom) =>
    jsonDecode(File('test/fixtures/$nom').readAsStringSync()) as Map<String, dynamic>;
