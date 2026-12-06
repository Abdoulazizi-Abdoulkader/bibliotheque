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
    final s = h.session(maintenant: maintenant);
    await s.restaurer();
    await s.demarrer();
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
    final avant = h.session(maintenant: maintenant);
    await avant.demarrer();
    final (verificateur, _) = (await CoffreJetons().verificateur())!;
    avant.dispose();

    horloge = horloge.add(const Duration(minutes: 3));
    final apres = h.session(maintenant: maintenant);
    await apres.restaurer();
    await apres.terminer({'code': 'abc'});
    expect(client.appels, contains('echanger:abc:$verificateur'));
    expect(apres.lecteur!.nom, 'Aïcha Issa');
    expect(apres.erreur, isNull);
    expect(await CoffreJetons().verificateur(), isNull);
  });

  test('retour sans vérificateur', () async {
    final s = h.session(maintenant: maintenant);
    await s.restaurer();
    await s.terminer({'code': 'abc'});
    final erreur = s.erreur!;
    expect(erreur.message, 'La connexion a expiré : recommencez.');
    expect(erreur.code, 'verificateur_absent');
    expect(client.compte('echanger'), 0);
  });

  test('vérificateur périmé (plus de 10 min)', () async {
    final s = h.session(maintenant: maintenant);
    await s.demarrer();
    horloge = horloge.add(const Duration(minutes: 11));
    await s.terminer({'code': 'abc'});
    expect(s.erreur!.code, 'verificateur_absent');
    expect(client.compte('echanger'), 0);
  });

  test('retour en erreur : le message du courtier est affiché', () async {
    final s = h.session(maintenant: maintenant);
    await s.restaurer();
    await s.terminer({'erreur': 'compte_ferme', 'message': 'Compte fermé.'});
    final erreur = s.erreur!;
    expect((erreur.message, erreur.code), ('Compte fermé.', 'compte_ferme'));
  });

  test('code refusé par le serveur', () async {
    client.surEchanger = (_, __) => throw const ErreurBibliotheque('x', code: 'code_invalide', statut: 400);
    final s = h.session(maintenant: maintenant);
    await s.demarrer();
    await s.terminer({'code': 'abc'});
    expect(s.enCours, isFalse);
    expect(s.erreur!.message, "Ce lien de connexion n'est plus valable : recommencez.");
  });

  test('session relue au démarrage, puis déconnexion', () async {
    await CoffreJetons().enregistrer(
        acces: 'a',
        rafraichissement: 'r',
        lecteur: const Lecteur(nom: 'Moussa Garba', categorie: 'ENSEIGNANT', matricule: 'UDDM1'));
    final s = h.session();
    expect(s.restauree, isFalse);
    await s.restaurer();
    expect(s.restauree, isTrue);
    expect(s.lecteur!.nom, 'Moussa Garba');
    await s.deconnecter();
    expect(s.lecteur, isNull);
    expect(await CoffreJetons().rafraichissement(), isNull);
  });

  test("l'app agent passe par l'ENT", () async {
    h = HoteTest(client, app: 'agent', fournisseur: 'ent');
    await h.session().demarrer();
    expect(h.ouvertes.single.path, '/auth/mobile/ent/');
    expect(h.ouvertes.single.queryParameters['app'], 'agent');
  });

  test('la génération change à la connexion et à la déconnexion, les écrans sont prévenus', () async {
    final s = h.session(maintenant: maintenant);
    await s.restaurer();
    var notifications = 0;
    s.addListener(() => notifications++);
    final g0 = s.generation;
    await s.demarrer();
    await s.terminer({'code': 'abc'});
    expect(s.generation, g0 + 1);
    await s.deconnecter();
    expect(s.generation, g0 + 2);
    expect(notifications, greaterThanOrEqualTo(2));
  });

  test('un retour sans code ne change rien', () async {
    final s = h.session(maintenant: maintenant);
    await s.restaurer();
    final g0 = s.generation;
    await s.terminer({});
    expect((s.generation, s.erreur, s.enCours), (g0, null, false));
  });

  test("ouvrirConnexion reçoit le courtier et le défi (app étudiante)", () async {
    final recus = <(Uri, String)>[];
    h.ouvrirConnexion = (courtier, defi) async => recus.add((courtier, defi));
    await h.session(maintenant: maintenant).demarrer();
    expect(h.ouvertes, isEmpty, reason: "l'hôte ouvre lui-même");
    final (courtier, defi) = recus.single;
    expect(courtier.path, '/auth/mobile/escolarite/');
    expect(courtier.queryParameters['code_challenge'], defi);
    final (verificateur, _) = (await CoffreJetons().verificateur())!;
    expect(defiS256(verificateur), defi);
  });

  test('ouvrirConnexion qui lève : erreur affichable, rien en cours', () async {
    h.ouvrirConnexion = (_, __) async => throw Exception('pas de navigateur');
    final s = h.session(maintenant: maintenant);
    await s.demarrer();
    expect(s.erreur!.code, 'navigateur');
    expect(s.erreur!.message, "Impossible d'ouvrir la connexion.");
    expect(s.enCours, isFalse);
  });
}
