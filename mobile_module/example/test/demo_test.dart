import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm_demo/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  testWidgets('parcours complet en mode factice', (tester) async {
    await tester.pumpWidget(AppDemo(client: ClientBibliothequeFactice(latence: Duration.zero)));
    await tester.pumpAndSettle();
    expect(find.text('Hydrologie du Niger'), findsOneWidget);

    // Connexion : le courtier est simulé, retour sur « Mon compte ».
    await tester.tap(find.byTooltip('Mon compte'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Se connecter'));
    await tester.pumpAndSettle();
    expect(find.text('Mes prêts (1/3)'), findsOneWidget);
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();

    // Recherche puis réservation d'un livre sans exemplaire en rayon.
    await tester.enterText(find.byType(TextField), 'agronomie');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Agronomie sahélienne'));
    await tester.pumpAndSettle();
    final reserver = find.widgetWithText(FilledButton, 'Réserver');
    await tester.scrollUntilVisible(reserver, 200);
    await tester.tap(reserver);
    await tester.pumpAndSettle();
    expect(find.text('Réservation enregistrée.'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Réservé — rang 1'), 200);

    // La réservation figure dans le compte.
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Mon compte'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('En attente — rang 1'), 200);
    expect(find.text('Agronomie sahélienne'), findsOneWidget);
  });

  testWidgets('une notice numérique propose « Lire »', (tester) async {
    await tester.pumpWidget(AppDemo(client: ClientBibliothequeFactice(latence: Duration.zero)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Hydrologie du Niger'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Lire'), 200);
    expect(find.text('Lire'), findsOneWidget);
  });
}
