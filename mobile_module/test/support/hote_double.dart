import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'client_double.dart';

/// Hôte de test : capture les adresses ouvertes et les chemins demandés.
class HoteTest {
  HoteTest(this.client, {this.app = 'etudiant', this.fournisseur = 'escolarite'});

  final ClientTest client;
  final String app;
  final String fournisseur;
  final List<Uri> ouvertes = [];
  final List<String> chemins = [];

  HoteBibliotheque get hote => HoteBibliotheque(
        api: Uri.parse('https://bu.test/api/v1/'),
        site: Uri.parse('https://bu.test'),
        app: app,
        fournisseur: fournisseur,
        ouvrirNavigateur: (uri) async => ouvertes.add(uri),
        naviguer: (_, chemin) => chemins.add(chemin),
        client: client,
      );

  ProviderContainer conteneur({DateTime Function()? maintenant}) => ProviderContainer(overrides: [
        hoteProvider.overrideWithValue(hote),
        if (maintenant != null) maintenantProvider.overrideWithValue(maintenant),
      ]);

  /// Écran du paquet dans une app minimale, en français.
  Widget app_(Widget ecran) => MaterialApp(
        locale: const Locale('fr'),
        supportedLocales: const [Locale('fr')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        builder: (_, navigateur) => BibliothequeScope(hote: hote, child: navigateur!),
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
