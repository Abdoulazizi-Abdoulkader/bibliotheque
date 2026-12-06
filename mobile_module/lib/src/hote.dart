import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api/client.dart';

/// Affiche un PDF reçu en octets.
typedef AfficheurPdf = Widget Function(BuildContext context, Uint8List octets);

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
    this.ouvrirConnexion,
    this.maintenant = DateTime.now,
    this.afficheurPdf,
    this.apresConnexion,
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

  /// Ouvre la connexion à la place du paquet : `courtier` est l'adresse complète du courtier (défi compris), `defi`
  /// le défi PKCE S256. L'app étudiante passe par l'eScolarité (lien à usage unique, sans second mot de passe).
  /// `null` : `ouvrirNavigateur(courtier)`.
  final Future<void> Function(Uri courtier, String defi)? ouvrirConnexion;

  /// Horloge (surchargeable en test).
  final DateTime Function() maintenant;

  /// Afficheur des PDF ; `null` : pdfx (qui exige Android ou iOS).
  final AfficheurPdf? afficheurPdf;

  /// Appelé une fois le lecteur connecté par le retour du courtier, à la place de la navigation du paquet. Le lien de
  /// retour remplace la pile de l'hôte (et, à froid, saute son écran de démarrage) : l'hôte y rebâtit la sienne, par
  /// exemple son accueil puis `${prefixe}/compte`. `null` : revenir à l'écran précédent, sinon ouvrir le compte.
  final void Function(BuildContext context)? apresConnexion;
}
