import 'dart:async';

import 'package:bibliotheque_uddm/src/api/client_dio.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:bibliotheque_uddm/src/erreurs.dart';
import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/adaptateur_factice.dart';
import 'support/fixtures.dart';

final api = Uri.parse('https://bu.test/api/v1/');

void main() {
  late CoffreJetons coffre;
  late AdaptateurFactice adaptateur;
  late int sessionsExpirees;

  ClientBibliothequeDio client() {
    final dio = Dio()..httpClientAdapter = adaptateur;
    return ClientBibliothequeDio(
      api: api,
      coffre: coffre,
      dio: dio,
      dioFichiers: Dio()..httpClientAdapter = adaptateur,
      surSessionExpiree: () => sessionsExpirees++,
    );
  }

  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    coffre = CoffreJetons();
    await coffre.enregistrer(acces: 'ancien', rafraichissement: 'r1');
    sessionsExpirees = 0;
    adaptateur = AdaptateurFactice((o) => Reponse(200, fixture('moi.json')));
  });

  test('pose le jeton Bearer', () async {
    await client().moi();
    expect(adaptateur.requetes.single.headers['Authorization'], 'Bearer ancien');
    expect(adaptateur.requetes.single.uri.toString(), 'https://bu.test/api/v1/moi/');
  });

  test('une 400 garde detail et code', () async {
    adaptateur.repondre = (o) => Reponse(400, fixture('erreur_400.json'));
    await expectLater(
      client().reserver(15),
      throwsA(isA<ErreurBibliotheque>()
          .having((e) => e.message, 'message', 'Vous avez déjà réservé ce document.')
          .having((e) => e.code, 'code', 'deja_reservee')
          .having((e) => e.statut, 'statut', 400)),
    );
  });

  test('une 404 a un message fixe', () async {
    adaptateur.repondre = (o) => Reponse(404, {'detail': 'Pas trouvé.'});
    await expectLater(client().notice(1),
        throwsA(isA<ErreurBibliotheque>().having((e) => e.message, 'message', "Ce document n'est pas disponible.")));
  });

  test('erreur réseau traduite', () async {
    adaptateur.repondre = (o) => throw DioException.connectionError(requestOptions: o, reason: 'hors ligne');
    await expectLater(
        client().rechercher(q: 'x'),
        throwsA(isA<ErreurBibliotheque>().having((e) => e.code, 'code', 'reseau').having(
            (e) => e.message, 'message', 'Connexion impossible. Vérifiez votre accès à Internet, puis réessayez.')));
  });

  test('erreur serveur traduite', () async {
    adaptateur.repondre = (o) => Reponse(502, {});
    await expectLater(client().moi(), throwsA(isA<ErreurBibliotheque>().having((e) => e.code, 'code', 'serveur')));
  });

  test('rafraîchit une fois pour plusieurs requêtes', () async {
    final relache = Completer<void>();
    adaptateur.repondre = (o) async {
      if (o.uri.path.endsWith('auth/rafraichir/')) {
        expect(o.data, {'refresh': 'r1'});
        return Reponse(200, fixture('rafraichir.json')..['access'] = 'nouveau');
      }
      if (o.headers['Authorization'] == 'Bearer ancien') {
        await relache.future;
        return Reponse(401, {'detail': 'expiré', 'code': 'token_not_valid'});
      }
      return Reponse(200, fixture('moi.json'));
    };
    final c = client();
    final deux = Future.wait([c.moi(), c.moi()]);
    await Future<void>.delayed(const Duration(milliseconds: 10));
    relache.complete();
    final comptes = await deux;
    expect(comptes, hasLength(2));
    expect(adaptateur.vers('auth/rafraichir/'), hasLength(1));
    final rejoues = adaptateur.vers('moi/').where((r) => r.headers['Authorization'] == 'Bearer nouveau');
    expect(rejoues, hasLength(2));
    expect(await coffre.acces(), 'nouveau');
  });

  test('rafraîchissement refusé : déconnecte sans boucle', () async {
    adaptateur.repondre = (o) => Reponse(401, {'detail': 'expiré', 'code': 'token_not_valid'});
    await expectLater(
        client().moi(), throwsA(isA<ErreurBibliotheque>().having((e) => e.code, 'code', 'session_expiree')));
    expect(adaptateur.vers('auth/rafraichir/'), hasLength(1));
    expect(sessionsExpirees, 1);
    expect(await coffre.acces(), isNull);
    expect(await coffre.rafraichissement(), isNull);
  });

  test('télécharger sans authentification', () async {
    adaptateur.repondre = (o) => Reponse(200, null, [37, 80, 68, 70]);
    final octets = await client().telecharger('https://bu.test/api/v1/fichiers/jeton/');
    expect(octets, [37, 80, 68, 70]);
    expect(adaptateur.requetes.single.headers.containsKey('Authorization'), isFalse);
  });

  test('paramètres de recherche', () async {
    adaptateur.repondre = (o) => Reponse(200, fixture('catalogue.json'));
    final c = client();
    await c.rechercher(q: 'crues', type: 'LIVRE', disponible: true, numerique: true, page: 2);
    expect(adaptateur.requetes.last.uri.queryParameters,
        {'q': 'crues', 'type': 'LIVRE', 'disponible': '1', 'numerique': '1', 'page': '2'});
    await c.rechercher();
    expect(adaptateur.requetes.last.uri.queryParameters, isEmpty);
  });

  test('échange de code : jetons et lecteur enregistrés', () async {
    FlutterSecureStorage.setMockInitialValues({});
    coffre = CoffreJetons();
    adaptateur.repondre = (o) => Reponse(200, fixture('echange.json'));
    final lecteur = await client().echanger('abc', 'v' * 64);
    expect(lecteur.nom, 'Aïcha Issa');
    expect(adaptateur.requetes.single.data, {'code': 'abc', 'code_verifier': 'v' * 64});
    expect(adaptateur.requetes.single.headers.containsKey('Authorization'), isFalse);
    expect(await coffre.acces(), 'jeton-acces-demo');
    expect((await coffre.lecteur())!.matricule, 'UDDM26001');
  });

  test('déconnecter vide le coffre même si le serveur échoue', () async {
    adaptateur.repondre = (o) => throw DioException.connectionError(requestOptions: o, reason: 'hors ligne');
    await client().deconnecter();
    expect(await coffre.rafraichissement(), isNull);
  });
}
