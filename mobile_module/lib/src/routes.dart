import 'package:flutter/material.dart';

import 'ecrans/compte_ecran.dart';
import 'ecrans/connexion_ecran.dart';
import 'ecrans/liseuse_ecran.dart';
import 'ecrans/notice_ecran.dart';
import 'ecrans/recherche_ecran.dart';
import 'erreurs.dart';
import 'widgets/etat_erreur.dart';

/// Une route à déclarer dans l'app hôte (go_router 12 ou 14, ou `Navigator`).
class RouteBibliotheque {
  const RouteBibliotheque(this.chemin, this.construire);

  /// Motif au format go_router, `:nom` pour un paramètre.
  final String chemin;

  /// `parametres` : ceux du chemin ; `requete` : la chaîne de requête.
  final Widget Function(BuildContext context, Map<String, String> parametres, Map<String, String> requete) construire;
}

Widget _avecId(String? brut, Widget Function(int id) ecran) {
  final id = int.tryParse(brut ?? '');
  if (id == null) {
    return Scaffold(
      appBar: AppBar(title: const Text('Bibliothèque')),
      body: const EtatErreur(ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404)),
    );
  }
  return ecran(id);
}

/// Les écrans du paquet, sous `prefixe` (le même que `HoteBibliotheque.prefixe`).
List<RouteBibliotheque> routesBibliotheque({String prefixe = '/bibliotheque'}) => [
      RouteBibliotheque(prefixe, (_, __, ___) => const RechercheEcran()),
      RouteBibliotheque('$prefixe/notice/:id', (_, p, __) => _avecId(p['id'], (id) => NoticeEcran(id: id))),
      RouteBibliotheque('$prefixe/lire/:id', (_, p, __) => _avecId(p['id'], (id) => LiseuseEcran(ressourceId: id))),
      RouteBibliotheque('$prefixe/compte', (_, __, ___) => const CompteEcran()),
      RouteBibliotheque('$prefixe/connexion', (_, __, requete) => ConnexionEcran(parametres: requete)),
    ];

/// Paramètres de `chemin` selon `motif`, ou `null` s'il ne correspond pas.
Map<String, String>? extraireParametres(String motif, String chemin) {
  final m = motif.split('/');
  final c = Uri.parse(chemin).path.split('/');
  if (m.length != c.length) return null;
  final parametres = <String, String>{};
  for (var i = 0; i < m.length; i++) {
    if (m[i].startsWith(':')) {
      if (c[i].isEmpty) return null;
      parametres[m[i].substring(1)] = Uri.decodeComponent(c[i]);
    } else if (m[i] != c[i]) {
      return null;
    }
  }
  return parametres;
}

/// Route de `chemin` (requête ignorée), ou `null`.
RouteBibliotheque? trouverRoute(List<RouteBibliotheque> routes, String chemin) {
  for (final r in routes) {
    if (extraireParametres(r.chemin, chemin) != null) return r;
  }
  return null;
}
