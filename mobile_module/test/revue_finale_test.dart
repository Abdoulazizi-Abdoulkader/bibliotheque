import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/fixtures.dart';
import 'support/hote_double.dart';

/// Correctifs de la revue finale du lot 7.
void main() {
  late ClientTest client;
  late HoteTest h;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest(coffre: CoffreJetons());
    h = HoteTest(client);
  });

  testWidgets('une connexion recharge la notice affichée', (tester) async {
    client.surNotice =
        (_) => Notice.fromJson(fixture(client.compte('echanger') == 0 ? 'notice_anonyme.json' : 'notice.json'));
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    expect(client.compte('notice'), 1);
    final session = BibliothequeScope.lire(tester.element(find.byType(NoticeEcran))).session;
    await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
    await session.terminer({'code': 'abc'});
    await tester.pumpAndSettle();
    expect(client.compte('notice'), 2);
    await tester.scrollUntilVisible(find.text('Réservé — rang 1'), 200);
    expect(find.text('Connectez-vous pour réserver'), findsNothing);
  });

  testWidgets('un second retour du courtier sur la même page est traité', (tester) async {
    final requete = ValueNotifier<Map<String, String>>({'erreur': 'annule', 'message': 'Connexion annulée.'});
    await tester.pumpWidget(h.app_(ValueListenableBuilder<Map<String, String>>(
      valueListenable: requete,
      builder: (_, p, __) => ConnexionEcran(key: const ValueKey('/bibliotheque/connexion'), parametres: p),
    )));
    await tester.pumpAndSettle();
    expect(find.text('Connexion annulée.'), findsOneWidget);
    await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
    requete.value = {'code': 'abc'};
    await tester.pumpAndSettle();
    expect(client.compte('echanger'), 1);
    expect(h.chemins, ['/bibliotheque/compte']);
  });

  testWidgets("le coffre utilise le stockage fourni par l'hôte", (tester) async {
    const stockage =
        FlutterSecureStorage(iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock_this_device));
    final hote = h.hote;
    late EtatBibliotheque etat;
    await tester.pumpWidget(BibliothequeScope(
      hote: HoteBibliotheque(
        api: hote.api,
        site: hote.site,
        app: hote.app,
        fournisseur: hote.fournisseur,
        ouvrirNavigateur: hote.ouvrirNavigateur,
        naviguer: hote.naviguer,
        stockage: stockage,
      ),
      child: Builder(builder: (context) {
        etat = BibliothequeScope.of(context);
        return const SizedBox();
      }),
    ));
    expect(identical(etat.session.coffre.stockage, stockage), isTrue);
  });

  test("l'hôte ferme la session bibliothèque à sa propre déconnexion", () async {
    await CoffreJetons().enregistrer(acces: 'a', rafraichissement: 'r');
    await deconnecterBibliotheque(h.hote);
    expect(client.compte('deconnecter'), 1);
    expect(await CoffreJetons().rafraichissement(), isNull);
  });

  testWidgets("la déconnexion de l'hôte vide aussi les écrans ouverts", (tester) async {
    await CoffreJetons().enregistrer(
        acces: 'a',
        rafraichissement: 'r',
        lecteur: const Lecteur(nom: 'Aïcha Issa', categorie: 'ETUDIANT', matricule: 'UDDM26001'));
    await tester.pumpWidget(h.app_(const CompteEcran()));
    await tester.pumpAndSettle();
    expect(find.text('Se connecter'), findsNothing);
    await deconnecterBibliotheque(h.hote);
    await tester.pumpAndSettle();
    expect(find.text('Se connecter'), findsOneWidget);
    expect(await CoffreJetons().rafraichissement(), isNull);
  });
}
