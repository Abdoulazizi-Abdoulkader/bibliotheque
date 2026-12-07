import 'dart:async';
import 'dart:typed_data';

import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/hote_double.dart';

/// Correctifs de la revue finale du lot 7b (démarrage à froid, téléphone partagé).
void main() {
  late ClientTest client;
  late HoteTest h;
  const aicha = Lecteur(nom: 'Aïcha Issa', categorie: 'ETUDIANT', matricule: 'UDDM26001');

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest(coffre: CoffreJetons());
    h = HoteTest(client);
  });

  Future<void> coffreConnecte() =>
      CoffreJetons().enregistrer(acces: 'a', rafraichissement: 'r', lecteur: aicha);

  group('Ouverture de la connexion (I4)', () {
    test("pendant l'ouverture, la session est occupée et un second appui ne relance rien", () async {
      final ouverture = Completer<void>();
      var appels = 0;
      h.ouvrirConnexion = (_, __) {
        appels++;
        return ouverture.future;
      };
      final s = h.session();
      await s.restaurer();
      final premier = s.demarrer();
      await pumpEventQueue();
      expect(s.enCours, isTrue);
      await s.demarrer();
      expect(appels, 1);
      ouverture.complete();
      await premier;
      expect(s.enCours, isFalse);
    });

    test("l'échec de l'ouverture libère la session", () async {
      h.ouvrirConnexion = (_, __) async => throw Exception('hors ligne');
      final s = h.session();
      await s.demarrer();
      expect((s.enCours, s.erreur?.code), (false, 'navigateur'));
    });
  });

  group("Identité de l'hôte (I2)", () {
    test('relue du coffre sous un autre matricule : la bibliothèque est fermée', () async {
      await coffreConnecte();
      final s = h.session()..identite = 'UDDM26999';
      await s.restaurer();
      await pumpEventQueue();
      expect(s.lecteur, isNull);
      expect(s.erreur?.code, 'autre_lecteur');
      expect(client.compte('deconnecter'), 1);
      expect(await CoffreJetons().rafraichissement(), isNull);
    });

    test("l'hôte change de compte pendant que la bibliothèque est ouverte", () async {
      await coffreConnecte();
      final s = h.session()..identite = 'UDDM26001';
      await s.restaurer();
      expect(s.lecteur, isNotNull);
      s.identite = 'UDDM26999';
      await pumpEventQueue();
      expect(s.lecteur, isNull);
    });

    test('même matricule, à la casse et aux espaces près : rien ne change', () async {
      await coffreConnecte();
      final s = h.session()..identite = ' uddm26001 ';
      await s.restaurer();
      await pumpEventQueue();
      expect(s.lecteur?.matricule, 'UDDM26001');
      expect(client.compte('deconnecter'), 0);
    });

    test("sans identité (mode factice, hôte pas encore connecté) : aucun contrôle", () async {
      await coffreConnecte();
      final s = h.session()..identite = null;
      await s.restaurer();
      await pumpEventQueue();
      expect(s.lecteur, isNotNull);
    });

    test('connexion avec un autre compte que celui de l\'hôte (navigateur partagé) : refusée', () async {
      final s = h.session()..identite = 'UDDM26999';
      await s.restaurer();
      await s.demarrer();
      await s.terminer({'code': 'abc'});
      await pumpEventQueue();
      expect(s.lecteur, isNull);
      expect(s.erreur?.code, 'autre_lecteur');
    });

    testWidgets('BibliothequeScope transmet le matricule de l\'hôte', (tester) async {
      await coffreConnecte();
      h.identite = 'UDDM26999';
      await tester.pumpWidget(h.app_(const CompteEcran()));
      await tester.pumpAndSettle();
      expect(find.text('Se connecter'), findsOneWidget);
    });
  });

  group('Retour du courtier à froid (I1)', () {
    testWidgets("une fois connecté, l'hôte reprend la main (apresConnexion)", (tester) async {
      final repris = <String>[];
      h.apresConnexion = (context) => repris.add('repris');
      await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
      await tester.pumpWidget(h.app_(const ConnexionEcran(parametres: {'code': 'abc'})));
      await tester.pumpAndSettle();
      expect(client.compte('echanger'), 1);
      expect(repris, ['repris']);
      expect(h.chemins, isEmpty);
    });

    testWidgets('lecteur déjà connecté : pas de bouton « Se connecter », un accès au compte', (tester) async {
      await coffreConnecte();
      await tester.pumpWidget(h.app_(const ConnexionEcran()));
      await tester.pumpAndSettle();
      expect(find.text('Se connecter'), findsNothing);
      expect(find.textContaining('Aïcha Issa'), findsOneWidget);
      await tester.tap(find.text('Mon compte'));
      expect(h.chemins, ['/bibliotheque/compte']);
    });
  });

  group('Points mineurs reportés', () {
    test('M2 — fermée pendant une restauration : aucune notification après dispose', () async {
      await coffreConnecte();
      final s = h.session();
      final enVol = s.restaurer();
      s.dispose();
      await enVol;
    });

    test('M2 — fermée pendant un échange ou une déconnexion : aucune notification après dispose', () async {
      final s = h.session();
      await s.restaurer();
      await s.demarrer();
      final echange = s.terminer({'code': 'abc'});
      final sortie = s.deconnecter();
      s.dispose();
      await echange;
      await sortie;
    });

    test("M3 — déconnexion de l'hôte pendant l'échange : le lecteur n'est pas reposé", () async {
      final echange = Completer<Lecteur>();
      client.surEchanger = (_, __) => echange.future;
      final s = h.session();
      await s.restaurer();
      await s.demarrer();
      final enCours = s.terminer({'code': 'abc'});
      await pumpEventQueue();
      await s.deconnecter();
      echange.complete(aicha);
      await enCours;
      expect(s.lecteur, isNull);
      expect(await CoffreJetons().rafraichissement(), isNull);
    });

    testWidgets('M5 — la liseuse redemande l\'accès quand le lecteur change', (tester) async {
      await coffreConnecte();
      h.afficheurPdf = (_, Uint8List o) => Text('PDF de ${o.length} octets', textDirection: TextDirection.ltr);
      await tester.pumpWidget(h.app_(const LiseuseEcran(ressourceId: 5)));
      await tester.pumpAndSettle();
      expect(client.compte('acces'), 1);
      client.surAcces = (_) => throw const ErreurBibliotheque('Document introuvable.', code: 'introuvable');
      final session = BibliothequeScope.lire(tester.element(find.byType(LiseuseEcran))).session;
      await tester.runAsync(session.deconnecter);
      await tester.pumpAndSettle();
      expect(client.compte('acces'), 2);
      expect(find.text('PDF de 4 octets'), findsNothing);
    });

    testWidgets('M7 — déjà connecté à froid : « Mon compte » attend la fin de l\'échange', (tester) async {
      await coffreConnecte();
      await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
      final echange = Completer<Lecteur>();
      client.surEchanger = (_, __) => echange.future;
      await tester.pumpWidget(h.app_(const ConnexionEcran(parametres: {'code': 'abc'})));
      for (var i = 0; i < 5; i++) {
        await tester.pump(const Duration(milliseconds: 20));
      }
      expect(client.compte('echanger'), 1);
      expect(h.chemins, isEmpty);
      echange.complete(aicha);
      await tester.pumpAndSettle();
      expect(h.chemins, ['/bibliotheque/compte']);
    });
  });
}
