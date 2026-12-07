import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({'jeton_hote': 'x'}));

  test('enregistrer puis relire', () async {
    final c = CoffreJetons();
    expect(await c.acces(), isNull);
    await c.enregistrer(
        acces: 'a',
        rafraichissement: 'r',
        lecteur: const Lecteur(nom: 'Aïcha Issa', categorie: 'ETUDIANT', matricule: 'UDDM26001'));
    expect(await c.acces(), 'a');
    expect(await c.rafraichissement(), 'r');
    expect((await c.lecteur())!.nom, 'Aïcha Issa');
    await c.enregistrer(acces: 'b', rafraichissement: 'r');
    expect(await c.acces(), 'b');
    expect((await c.lecteur())!.matricule, 'UDDM26001', reason: 'sans lecteur, l\'ancien est gardé');
  });

  test('effacer ne touche pas aux jetons de l\'hôte', () async {
    final c = CoffreJetons();
    await c.enregistrer(acces: 'a', rafraichissement: 'r');
    await c.poserVerificateur('v', DateTime(2026, 12, 6, 10));
    await c.effacer();
    expect(await c.acces(), isNull);
    expect(await c.verificateur(), isNull);
    expect(await const FlutterSecureStorage().read(key: 'jeton_hote'), 'x');
  });

  test('vérificateur et sa date', () async {
    final c = CoffreJetons();
    await c.poserVerificateur('v', DateTime(2026, 12, 6, 10, 30));
    final (v, le) = (await c.verificateur())!;
    expect((v, le), ('v', DateTime(2026, 12, 6, 10, 30)));
    await c.oublierVerificateur();
    expect(await c.verificateur(), isNull);
  });
}
