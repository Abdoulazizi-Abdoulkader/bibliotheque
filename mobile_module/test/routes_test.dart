import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/client_double.dart';
import 'support/hote_double.dart';

void main() {
  test('cinq routes sous le préfixe', () {
    expect(routesBibliotheque().map((r) => r.chemin), [
      '/bibliotheque',
      '/bibliotheque/notice/:id',
      '/bibliotheque/lire/:id',
      '/bibliotheque/compte',
      '/bibliotheque/connexion',
    ]);
    expect(routesBibliotheque(prefixe: '/services/bu').first.chemin, '/services/bu');
  });

  test('extraire les paramètres', () {
    expect(extraireParametres('/bibliotheque/notice/:id', '/bibliotheque/notice/12'), {'id': '12'});
    expect(extraireParametres('/bibliotheque/notice/:id', '/bibliotheque/compte'), isNull);
    expect(extraireParametres('/bibliotheque', '/bibliotheque'), <String, String>{});
  });

  test('trouver une route', () {
    final routes = routesBibliotheque();
    expect(trouverRoute(routes, '/bibliotheque/lire/5')!.chemin, '/bibliotheque/lire/:id');
    expect(trouverRoute(routes, '/bibliotheque/connexion?code=abc')!.chemin, '/bibliotheque/connexion');
    expect(trouverRoute(routes, '/ailleurs'), isNull);
  });

  testWidgets('chaque route construit son écran ; un identifiant illisible ne plante pas', (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    final h = HoteTest(ClientTest());
    final routes = routesBibliotheque();
    Future<void> ouvrir(String chemin, Type attendu) async {
      final uri = Uri.parse(chemin);
      final route = trouverRoute(routes, chemin)!;
      final p = extraireParametres(route.chemin, uri.path)!;
      await tester.pumpWidget(h.app_(Builder(builder: (c) => route.construire(c, p, uri.queryParameters))));
      await tester.pumpAndSettle();
      expect(find.byType(attendu), findsOneWidget, reason: chemin);
    }

    await ouvrir('/bibliotheque', RechercheEcran);
    await ouvrir('/bibliotheque/notice/15', NoticeEcran);
    await ouvrir('/bibliotheque/compte', CompteEcran);
    await ouvrir('/bibliotheque/connexion?erreur=annule&message=Connexion%20annul%C3%A9e.', ConnexionEcran);
    expect(find.text('Connexion annulée.'), findsOneWidget);
    await ouvrir('/bibliotheque/notice/abc', Scaffold);
    expect(find.text(ErreurBibliotheque.absent), findsOneWidget);
  });
}
