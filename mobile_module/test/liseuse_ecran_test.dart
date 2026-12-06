import 'dart:typed_data';

import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/fixtures.dart';
import 'support/hote_double.dart';

void main() {
  late ClientTest client;
  late HoteTest h;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest();
    h = HoteTest(client);
  });

  /// pdfx exige la plate-forme : un afficheur factice montre le nombre d'octets reçus.
  Widget liseuse(int id) => h.app_(ProviderScope(
        overrides: [afficheurPdfProvider.overrideWithValue((_, Uint8List o) => Text('PDF de ${o.length} octets'))],
        child: LiseuseEcran(ressourceId: id),
      ));

  testWidgets('un PDF est téléchargé en mémoire puis affiché', (tester) async {
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    expect(find.text('PDF de 4 octets'), findsOneWidget);
    expect(client.appels,
        ['acces:5', 'telecharger:https://bibliotheque.uddm.edu.ne/api/v1/fichiers/jeton-de-demonstration/']);
    await verifierAccessibilite(tester);
  });

  testWidgets("rouvrir redemande l'accès", (tester) async {
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    expect(client.compte('acces'), 2);
  });

  testWidgets('un lien s\'ouvre dans le navigateur', (tester) async {
    client.surAcces = (_) => const Acces(nature: 'LIEN', url: 'https://exemple.org/article', telechargeable: false);
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    expect(h.ouvertes, [Uri.parse('https://exemple.org/article')]);
    expect(client.compte('telecharger'), 0);
  });

  testWidgets('EPUB téléchargeable : navigateur ; sinon message', (tester) async {
    client.surAcces =
        (_) => const Acces(nature: 'EPUB', url: 'https://bu.test/f/', expireDans: 300, telechargeable: true);
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    expect(h.ouvertes, hasLength(1));

    client.surAcces =
        (_) => const Acces(nature: 'EPUB', url: 'https://bu.test/f/', expireDans: 300, telechargeable: false);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(liseuse(6));
    await tester.pumpAndSettle();
    expect(find.text('Ce document ne se lit pas sur mobile.'), findsOneWidget);
    expect(h.ouvertes, hasLength(1));
  });

  testWidgets('document absent : message, sans Réessayer', (tester) async {
    client.surAcces = (_) => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404);
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    expect(find.text(ErreurBibliotheque.absent), findsOneWidget);
    expect(find.text('Réessayer'), findsNothing);
  });

  testWidgets('téléchargement coupé : Réessayer redemande une adresse', (tester) async {
    var essais = 0;
    client.surTelecharger = (_) {
      if (essais++ == 0) throw const ErreurBibliotheque(ErreurBibliotheque.reseau, code: 'reseau');
      return Uint8List(10);
    };
    await tester.pumpWidget(liseuse(5));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(find.text('PDF de 10 octets'), findsOneWidget);
    expect(client.compte('acces'), 2);
  });

  test('fixture acces.json lisible', () => expect(Acces.fromJson(fixture('acces.json')).nature, 'PDF'));
}
