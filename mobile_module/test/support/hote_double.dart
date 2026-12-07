import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter_test/flutter_test.dart';

import 'client_double.dart';

/// Hôte de test : capture les adresses ouvertes et les chemins demandés.
class HoteTest {
  HoteTest(this.client, {this.app = 'etudiant', this.fournisseur = 'escolarite', this.maintenant, this.afficheurPdf});

  final ClientTest client;
  final String app;
  final String fournisseur;
  final List<Uri> ouvertes = [];
  final List<String> chemins = [];
  DateTime Function()? maintenant;
  AfficheurPdf? afficheurPdf;
  Future<void> Function(Uri courtier, String defi)? ouvrirConnexion;
  void Function(BuildContext context)? apresConnexion;

  /// Matricule du compte de l'hôte, passé à `BibliothequeScope.identite`.
  String? identite;

  HoteBibliotheque get hote => HoteBibliotheque(
        api: Uri.parse('https://bu.test/api/v1/'),
        site: Uri.parse('https://bu.test'),
        app: app,
        fournisseur: fournisseur,
        ouvrirNavigateur: (uri) async => ouvertes.add(uri),
        naviguer: (_, chemin) => chemins.add(chemin),
        client: client,
        maintenant: maintenant ?? DateTime.now,
        afficheurPdf: afficheurPdf,
        ouvrirConnexion: ouvrirConnexion,
        apresConnexion: apresConnexion,
      );

  /// Session seule, hors widgets (coffre sur le stockage simulé).
  SessionBibliotheque session({DateTime Function()? maintenant}) {
    if (maintenant != null) this.maintenant = maintenant;
    return SessionBibliotheque(hote: hote, coffre: CoffreJetons(), client: client);
  }

  /// Écran du paquet dans une app minimale, en français.
  Widget app_(Widget ecran) => MaterialApp(
        locale: const Locale('fr'),
        supportedLocales: const [Locale('fr')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        builder: (_, navigateur) => BibliothequeScope(hote: hote, identite: identite, child: navigateur!),
        home: ecran,
      );
}

/// Les trois contrôles d'accessibilité de Flutter, sur l'écran courant.
Future<void> verifierAccessibilite(WidgetTester tester) async {
  final poignee = tester.ensureSemantics();
  await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
  await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
  await expectLater(tester, meetsGuideline(textContrastGuideline));
  poignee.dispose();
}
