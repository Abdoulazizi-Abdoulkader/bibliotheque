import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/fixtures.dart';
import 'support/hote_double.dart';

final liste = find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable));

void main() {
  late ClientTest client;
  late HoteTest h;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    client = ClientTest();
    h = HoteTest(client);
  });

  testWidgets('affiche les résultats', (tester) async {
    await tester.pumpWidget(h.app_(const RechercheEcran()));
    await tester.pumpAndSettle();
    expect(find.text('Hydrologie du Niger'), findsOneWidget);
    expect(find.textContaining('Issa, Aïcha'), findsOneWidget);
    expect(find.text('1 disponible sur 2'), findsOneWidget);
    expect(find.text('42 résultats'), findsOneWidget);
    await tester.tap(find.text('Hydrologie du Niger'));
    expect(h.chemins, ['/bibliotheque/notice/12']);
    await verifierAccessibilite(tester);
  });

  testWidgets('la saisie et les filtres sont transmis', (tester) async {
    await tester.pumpWidget(h.app_(const RechercheEcran()));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'crues');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    expect(client.appels.last, 'rechercher:crues:null:false:false:1');
    await tester.tap(find.widgetWithText(FilterChip, 'Disponible'));
    await tester.pumpAndSettle();
    expect(client.appels.last, 'rechercher:crues:null:true:false:1');
    await tester.tap(find.widgetWithText(FilterChip, 'En ligne'));
    await tester.pumpAndSettle();
    expect(client.appels.last, 'rechercher:crues:null:true:true:1');
  });

  testWidgets('afficher plus charge la page 2', (tester) async {
    client.surRechercher = (c) {
      final json = fixture('catalogue.json');
      if (c['page'] == 2) {
        json['next'] = null;
        (json['results'] as List).first['id'] = 99;
        (json['results'] as List).first['titre'] = 'Page deux';
      }
      return PageNotices.fromJson(json);
    };
    await tester.pumpWidget(h.app_(const RechercheEcran()));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Afficher plus'), 200, scrollable: liste);
    await tester.tap(find.text('Afficher plus'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Page deux'), 200, scrollable: liste);
    expect(find.text('Page deux'), findsOneWidget);
    expect(find.text('Afficher plus'), findsNothing);
  });

  testWidgets('aucun résultat', (tester) async {
    client.surRechercher = (_) => const PageNotices(count: 0, aSuivante: false, results: []);
    await tester.pumpWidget(h.app_(const RechercheEcran()));
    await tester.pumpAndSettle();
    expect(find.text('Aucun résultat.'), findsOneWidget);
  });

  testWidgets('hors ligne : message et Réessayer', (tester) async {
    var essais = 0;
    client.surRechercher = (_) {
      if (essais++ == 0) throw const ErreurBibliotheque(ErreurBibliotheque.reseau, code: 'reseau');
      return PageNotices.fromJson(fixture('catalogue.json'));
    };
    await tester.pumpWidget(h.app_(const RechercheEcran()));
    await tester.pumpAndSettle();
    expect(find.text(ErreurBibliotheque.reseau), findsOneWidget);
    await verifierAccessibilite(tester);
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(find.text('Hydrologie du Niger'), findsOneWidget);
  });
}
