import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:bibliotheque_uddm/src/auth/pkce.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/hote_double.dart';

void main() {
  late ClientTest client;
  late HoteTest h;
  var horloge = DateTime(2026, 12, 6, 10);
  DateTime maintenant() => horloge;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest(coffre: CoffreJetons());
    h = HoteTest(client);
    horloge = DateTime(2026, 12, 6, 10);
  });

  test('démarrer ouvre le courtier', () async {
    final c = h.conteneur(maintenant: maintenant);
    await c.read(sessionProvider.future);
    await c.read(sessionProvider.notifier).demarrer();
    final uri = h.ouvertes.single;
    expect(uri.path, '/auth/mobile/escolarite/');
    expect(uri.queryParameters['app'], 'etudiant');
    expect(uri.queryParameters['code_challenge_method'], 'S256');
    final (verificateur, le) = (await CoffreJetons().verificateur())!;
    expect(uri.queryParameters['code_challenge'], defiS256(verificateur));
    expect(uri.queryParameters['code_challenge'], hasLength(43));
    expect(le, horloge);
  });

  test("terminer relit le vérificateur stocké (app tuée entre-temps)", () async {
    final avant = h.conteneur(maintenant: maintenant);
    await avant.read(sessionProvider.notifier).demarrer();
    final (verificateur, _) = (await CoffreJetons().verificateur())!;
    avant.dispose();

    horloge = horloge.add(const Duration(minutes: 3));
    final apres = h.conteneur(maintenant: maintenant);
    await apres.read(sessionProvider.future);
    await apres.read(sessionProvider.notifier).terminer({'code': 'abc'});
    expect(client.appels, contains('echanger:abc:$verificateur'));
    expect(apres.read(sessionProvider).value!.nom, 'Aïcha Issa');
    expect(await CoffreJetons().verificateur(), isNull);
  });

  test('retour sans vérificateur', () async {
    final c = h.conteneur(maintenant: maintenant);
    await c.read(sessionProvider.future);
    await c.read(sessionProvider.notifier).terminer({'code': 'abc'});
    final erreur = c.read(sessionProvider).error as ErreurBibliotheque;
    expect(erreur.message, 'La connexion a expiré : recommencez.');
    expect(erreur.code, 'verificateur_absent');
    expect(client.compte('echanger'), 0);
  });

  test('vérificateur périmé (plus de 10 min)', () async {
    final c = h.conteneur(maintenant: maintenant);
    await c.read(sessionProvider.notifier).demarrer();
    horloge = horloge.add(const Duration(minutes: 11));
    await c.read(sessionProvider.notifier).terminer({'code': 'abc'});
    expect((c.read(sessionProvider).error as ErreurBibliotheque).code, 'verificateur_absent');
    expect(client.compte('echanger'), 0);
  });

  test('retour en erreur : le message du courtier est affiché', () async {
    final c = h.conteneur(maintenant: maintenant);
    await c.read(sessionProvider.future);
    await c.read(sessionProvider.notifier).terminer({'erreur': 'compte_ferme', 'message': 'Compte fermé.'});
    final erreur = c.read(sessionProvider).error as ErreurBibliotheque;
    expect((erreur.message, erreur.code), ('Compte fermé.', 'compte_ferme'));
  });

  test('code refusé par le serveur', () async {
    client.surEchanger = (_, __) => throw const ErreurBibliotheque('x', code: 'code_invalide', statut: 400);
    final c = h.conteneur(maintenant: maintenant);
    await c.read(sessionProvider.notifier).demarrer();
    await c.read(sessionProvider.notifier).terminer({'code': 'abc'});
    expect((c.read(sessionProvider).error as ErreurBibliotheque).message,
        "Ce lien de connexion n'est plus valable : recommencez.");
  });

  test('session relue au démarrage, puis déconnexion', () async {
    await CoffreJetons().enregistrer(
        acces: 'a',
        rafraichissement: 'r',
        lecteur: const Lecteur(nom: 'Moussa Garba', categorie: 'ENSEIGNANT', matricule: 'UDDM1'));
    final c = h.conteneur();
    expect((await c.read(sessionProvider.future))!.nom, 'Moussa Garba');
    await c.read(sessionProvider.notifier).deconnecter();
    expect(c.read(sessionProvider).value, isNull);
    expect(await CoffreJetons().rafraichissement(), isNull);
  });

  test("l'app agent passe par l'ENT", () async {
    h = HoteTest(client, app: 'agent', fournisseur: 'ent');
    final c = h.conteneur();
    await c.read(sessionProvider.notifier).demarrer();
    expect(h.ouvertes.single.path, '/auth/mobile/ent/');
    expect(h.ouvertes.single.queryParameters['app'], 'agent');
  });
}
