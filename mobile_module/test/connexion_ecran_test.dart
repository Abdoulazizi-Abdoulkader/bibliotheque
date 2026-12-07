import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/hote_double.dart';

void main() {
  late HoteTest h;

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
    h = HoteTest(ClientTest(coffre: CoffreJetons()));
  });

  testWidgets('le bouton ouvre le courtier', (tester) async {
    await tester.pumpWidget(h.app_(const ConnexionEcran()));
    await tester.pumpAndSettle();
    expect(find.textContaining('eScolarité'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'Se connecter'));
    await tester.pumpAndSettle();
    expect(h.ouvertes, hasLength(1));
    await verifierAccessibilite(tester);
  });

  testWidgets("une erreur du courtier s'affiche", (tester) async {
    await tester
        .pumpWidget(h.app_(const ConnexionEcran(parametres: {'erreur': 'annule', 'message': 'Connexion annulée.'})));
    await tester.pumpAndSettle();
    expect(find.text('Connexion annulée.'), findsOneWidget);
    await verifierAccessibilite(tester);
  });

  testWidgets('connexion réussie : vers le compte', (tester) async {
    await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
    await tester.pumpWidget(h.app_(const ConnexionEcran(parametres: {'code': 'abc'})));
    await tester.pumpAndSettle();
    expect(h.client.compte('echanger'), 1);
    expect(h.chemins, ['/bibliotheque/compte']);
  });

  testWidgets("connexion réussie au-dessus d'un écran : retour à cet écran", (tester) async {
    await CoffreJetons().poserVerificateur('v' * 64, DateTime.now());
    await tester.pumpWidget(h.app_(Builder(
      builder: (c) => TextButton(
        onPressed: () => Navigator.push(
            c, MaterialPageRoute<void>(builder: (_) => const ConnexionEcran(parametres: {'code': 'abc'}))),
        child: const Text('Précédent'),
      ),
    )));
    await tester.tap(find.text('Précédent'));
    await tester.pumpAndSettle();
    expect(h.client.compte('echanger'), 1);
    expect(find.byType(ConnexionEcran), findsNothing);
    expect(find.text('Précédent'), findsOneWidget);
    expect(h.chemins, isEmpty);
  });
}
