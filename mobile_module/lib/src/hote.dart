import 'package:flutter/widgets.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/client.dart';

/// Ce que l'app hôte fournit au paquet.
class HoteBibliotheque {
  const HoteBibliotheque({
    required this.api,
    required this.site,
    required this.app,
    required this.fournisseur,
    required this.ouvrirNavigateur,
    required this.naviguer,
    this.prefixe = '/bibliotheque',
    this.client,
    this.stockage,
  });

  /// Base de l'API, `…/api/v1/`.
  final Uri api;

  /// Base du site, pour `/auth/mobile/…`.
  final Uri site;

  /// `etudiant` ou `agent` (réglage `APPS_MOBILES` du backend).
  final String app;

  /// `escolarite` (app étudiante) ou `ent` (app agent).
  final String fournisseur;

  /// Ouvre une adresse dans le navigateur du téléphone (connexion, lien externe).
  final Future<void> Function(Uri adresse) ouvrirNavigateur;

  /// Pousse un écran du paquet : `chemin` commence par [prefixe] (voir `routesBibliotheque`).
  final void Function(BuildContext context, String chemin) naviguer;

  final String prefixe;

  /// Remplace le client dio (mode factice, tests).
  final ClientBibliotheque? client;

  /// Le `FlutterSecureStorage` de l'hôte, **avec ses options** (`AndroidOptions`…) : deux modes mêlés sur Android
  /// migrent les clés de l'un vers l'autre, et le paquet perdrait sa session. `null` : options par défaut.
  final FlutterSecureStorage? stockage;
}

final hoteProvider = Provider<HoteBibliotheque>(
  (_) => throw StateError('BibliothequeScope absent : envelopper les écrans du paquet.'),
);

/// Horloge, surchargeable en test.
final maintenantProvider = Provider<DateTime Function()>((_) => DateTime.now);

/// À placer au-dessus des écrans du paquet (une fois, au-dessus du `Navigator` ou de la `ShellRoute`).
class BibliothequeScope extends StatelessWidget {
  const BibliothequeScope({super.key, required this.hote, required this.child});

  final HoteBibliotheque hote;
  final Widget child;

  @override
  Widget build(BuildContext context) => ProviderScope(overrides: [hoteProvider.overrideWithValue(hote)], child: child);
}
