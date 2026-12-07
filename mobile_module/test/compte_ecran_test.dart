import 'dart:async';

import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/fixtures.dart';
import 'support/hote_double.dart';

final liste = find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable)).first;

Compte compteAvec(void Function(Map<String, dynamic>) modifier) {
  final json = fixture('moi.json');
  modifier(json);
  return Compte.fromJson(json);
}

void main() {
  late ClientTest client;
  late HoteTest h;

  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    await CoffreJetons().enregistrer(
        acces: 'a',
        rafraichissement: 'r',
        lecteur: const Lecteur(nom: 'Aïcha Issa', categorie: 'ETUDIANT', matricule: 'UDDM26001'));
    client = ClientTest(coffre: CoffreJetons());
    h = HoteTest(client);
  });

  testWidgets('prêts, réservations et historique', (tester) async {
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.text('Mes prêts (1/3)'), findsOneWidget);
    expect(find.text('Hydrologie du Niger'), findsOneWidget);
    expect(find.textContaining('À rendre le 20/12/2026'), findsOneWidget);
    await verifierAccessibilite(tester);
    await tester.scrollUntilVisible(find.text('En attente — rang 1'), 200, scrollable: liste);
    expect(find.text('Rapport sur les crues de 2020'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Rendu le 12/10/2026'), 200, scrollable: liste);
    expect(find.text('Agronomie sahélienne'), findsOneWidget);
  });

  testWidgets('compte vide : le motif en tête', (tester) async {
    client.surMoi = () => Compte.fromJson(fixture('moi_vide.json'));
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.text("Inscription à l'année courante requise."), findsOneWidget);
    expect(find.text('Aucun prêt en cours.'), findsOneWidget);
    expect(find.text('Aucune réservation.'), findsOneWidget);
    await verifierAccessibilite(tester);
  });

  testWidgets('le retard est dit en toutes lettres', (tester) async {
    client.surMoi = () => compteAvec((j) => (j['prets'] as List).first
      ..['jours_de_retard'] = 3
      ..['renouvelable'] = false);
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.textContaining('En retard de 3 jours'), findsOneWidget);
    expect(find.text('Renouveler'), findsNothing);
  });

  testWidgets('renouveler recharge le compte', (tester) async {
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Renouveler'));
    await tester.pumpAndSettle();
    expect(client.appels, containsAllInOrder(['moi', 'renouveler:7', 'moi']));
    expect(find.text('Prêt renouvelé.'), findsOneWidget);
  });

  testWidgets('double appui : un seul renouvellement', (tester) async {
    final attente = Completer<Pret>();
    client.surRenouveler = (_) => attente.future;
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Renouveler'));
    await tester.pump();
    await tester.tap(find.byType(FilledButton).first, warnIfMissed: false);
    await tester.pump();
    expect(client.compte('renouveler'), 1);
    attente.complete(Pret.fromJson(fixture('pret.json')));
    await tester.pumpAndSettle();
  });

  testWidgets('annuler demande confirmation', (tester) async {
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    final annuler = find.widgetWithText(OutlinedButton, 'Annuler');
    await tester.scrollUntilVisible(annuler, 200, scrollable: liste);
    await tester.tap(annuler);
    await tester.pumpAndSettle();
    expect(find.text('Annuler cette réservation ?'), findsOneWidget);
    await tester.tap(find.text('Non'));
    await tester.pumpAndSettle();
    expect(client.compte('annuler'), 0);
    await tester.tap(annuler);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Oui'));
    await tester.pumpAndSettle();
    expect(client.compte('annuler:3'), 1);
  });

  testWidgets('sans session : la connexion', (tester) async {
    await CoffreJetons().effacer();
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(FilledButton, 'Se connecter'), findsOneWidget);
    expect(client.compte('moi'), 0);
  });

  testWidgets('se déconnecter', (tester) async {
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Se déconnecter'));
    await tester.pumpAndSettle();
    expect(client.compte('deconnecter'), 1);
    expect(find.widgetWithText(FilledButton, 'Se connecter'), findsOneWidget);
  });

  testWidgets('session expirée pendant le chargement : retour à la connexion', (tester) async {
    client.surMoi = () async {
      await CoffreJetons().effacer();
      throw const ErreurBibliotheque(ErreurBibliotheque.sessionExpiree, code: 'session_expiree', statut: 401);
    };
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(FilledButton, 'Se connecter'), findsOneWidget);
  });
}
