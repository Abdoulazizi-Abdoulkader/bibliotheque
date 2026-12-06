import 'dart:async';

import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/fixtures.dart';
import 'support/hote_double.dart';

Notice noticeAvec(void Function(Map<String, dynamic>) modifier) {
  final json = fixture('notice.json');
  modifier(json);
  return Notice.fromJson(json);
}

void main() {
  late ClientTest client;
  late HoteTest h;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest();
    h = HoteTest(client);
  });

  testWidgets('notice complète', (tester) async {
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    expect(find.text('Rapport sur les crues de 2020'), findsOneWidget);
    expect(find.textContaining('Hama, Zeinabou'), findsOneWidget);
    expect(find.text('Bibliothèque de la FSA'), findsOneWidget);
    expect(find.text('0 disponible sur 1'), findsNWidgets(2));
    await verifierAccessibilite(tester);
    await tester.scrollUntilVisible(find.text('Lire'), 200);
    await tester.tap(find.text('Lire'));
    expect(h.chemins, ['/bibliotheque/lire/5']);
    await tester.scrollUntilVisible(find.text('Réservé — rang 1'), 200);
    expect(find.text('Réservé — rang 1'), findsOneWidget);
  });

  testWidgets('ressource non lisible : la raison', (tester) async {
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text("Sous embargo jusqu'au 06/03/2027."), 200);
    expect(find.text("Sous embargo jusqu'au 06/03/2027."), findsOneWidget);
  });

  testWidgets('anonyme : invité à se connecter', (tester) async {
    client.surNotice = (_) => Notice.fromJson(fixture('notice_anonyme.json'));
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Connectez-vous pour réserver'), 200);
    await tester.tap(find.text('Connectez-vous pour réserver'));
    expect(h.chemins, ['/bibliotheque/connexion']);
  });

  testWidgets('mis de côté', (tester) async {
    client.surNotice = (_) => noticeAvec((j) => j['reservation']
      ..['statut'] = 'MISE_DE_COTE'
      ..['site'] = 'BU centrale'
      ..['expire_le'] = '2026-12-09');
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Mis de côté à BU centrale jusqu\'au 09/12/2026'), 200);
    expect(find.text('Mis de côté à BU centrale jusqu\'au 09/12/2026'), findsOneWidget);
  });

  testWidgets('double appui : une seule réservation', (tester) async {
    client.surNotice = (_) => noticeAvec((j) => j['reservation']
      ..['reservee'] = false
      ..['statut'] = null
      ..['rang'] = null
      ..['peut_reserver'] = true);
    final attente = Completer<Reservation>();
    client.surReserver = (_) => attente.future;
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    final bouton = find.widgetWithText(FilledButton, 'Réserver');
    await tester.scrollUntilVisible(bouton, 200);
    await tester.tap(bouton);
    await tester.pump();
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed, isNull);
    await tester.tap(find.byType(FilledButton), warnIfMissed: false);
    await tester.pump();
    expect(client.compte('reserver'), 1);
    attente.complete(Reservation.fromJson(fixture('reservation.json')));
    await tester.pumpAndSettle();
    expect(client.compte('notice'), 2, reason: 'la notice est rechargée après la réservation');
    expect(find.text('Réservation enregistrée.'), findsOneWidget);
  });

  testWidgets('refus : le detail de la 400', (tester) async {
    client.surNotice = (_) => noticeAvec((j) => j['reservation']
      ..['reservee'] = false
      ..['peut_reserver'] = true);
    client.surReserver = (_) =>
        throw const ErreurBibliotheque('Vous avez déjà réservé ce document.', code: 'deja_reservee', statut: 400);
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    final bouton = find.widgetWithText(FilledButton, 'Réserver');
    await tester.scrollUntilVisible(bouton, 200);
    await tester.tap(bouton);
    await tester.pumpAndSettle();
    expect(find.text('Vous avez déjà réservé ce document.'), findsOneWidget);
  });

  testWidgets('motif sans réservation possible', (tester) async {
    client.surNotice = (_) => noticeAvec((j) => j['reservation']
      ..['reservee'] = false
      ..['motif'] = "Inscription à l'année courante requise.");
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text("Inscription à l'année courante requise."), 200);
    expect(find.text("Inscription à l'année courante requise."), findsOneWidget);
  });

  testWidgets('notice absente', (tester) async {
    client.surNotice = (_) => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404);
    await tester.pumpWidget(h.app_(const NoticeEcran(id: 15)));
    await tester.pumpAndSettle();
    expect(find.text(ErreurBibliotheque.absent), findsOneWidget);
  });
}
