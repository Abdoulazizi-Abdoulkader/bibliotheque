import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../erreurs.dart';
import '../fournisseurs.dart';
import '../hote.dart';
import '../modeles.dart';
import 'pkce.dart';

/// Validité d'un vérificateur stocké : au-delà, le code du courtier (60 s) est de toute façon expiré.
const dureeVerificateur = Duration(minutes: 10);

/// Lecteur connecté à la bibliothèque, ou `null`.
class SessionNotifier extends AsyncNotifier<Lecteur?> {
  @override
  Future<Lecteur?> build() async {
    final coffre = ref.watch(coffreProvider);
    if (await coffre.rafraichissement() == null) return null;
    return coffre.lecteur();
  }

  /// Ouvre la connexion du courtier dans le navigateur ; le vérificateur est stocké, l'app pouvant être tuée.
  Future<void> demarrer() async {
    final hote = ref.read(hoteProvider);
    final verificateur = nouveauVerificateur();
    await ref.read(coffreProvider).poserVerificateur(verificateur, ref.read(maintenantProvider)());
    final base = hote.site.toString().endsWith('/') ? hote.site : Uri.parse('${hote.site}/');
    final adresse = base.resolve('auth/mobile/${hote.fournisseur}/').replace(queryParameters: {
      'app': hote.app,
      'code_challenge': defiS256(verificateur),
      'code_challenge_method': 'S256',
    });
    await hote.ouvrirNavigateur(adresse);
  }

  /// Retour du courtier : `parametres` est la requête du lien (`code`, ou `erreur` et `message`).
  Future<void> terminer(Map<String, String> parametres) async {
    final erreur = parametres['erreur'];
    if (erreur != null) {
      state = AsyncError(
          ErreurBibliotheque(parametres['message'] ?? 'La connexion a échoué.', code: erreur), StackTrace.current);
      return;
    }
    final code = parametres['code'];
    if (code == null || code.isEmpty) return;
    state = const AsyncLoading();
    state = await AsyncValue.guard(() async {
      final coffre = ref.read(coffreProvider);
      final stocke = await coffre.verificateur();
      final maintenant = ref.read(maintenantProvider)();
      if (stocke == null || maintenant.difference(stocke.$2) > dureeVerificateur) {
        await coffre.oublierVerificateur();
        throw const ErreurBibliotheque('La connexion a expiré : recommencez.', code: 'verificateur_absent');
      }
      try {
        return await ref.read(clientProvider).echanger(code, stocke.$1);
      } on ErreurBibliotheque catch (e) {
        if (e.code == 'code_invalide') {
          throw const ErreurBibliotheque("Ce lien de connexion n'est plus valable : recommencez.",
              code: 'code_invalide');
        }
        rethrow;
      } finally {
        await coffre.oublierVerificateur();
      }
    });
  }

  Future<void> deconnecter() async {
    await ref.read(clientProvider).deconnecter();
    state = const AsyncData(null);
  }
}
