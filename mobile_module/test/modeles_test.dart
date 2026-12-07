import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/fixtures.dart';

void main() {
  test('notice complète', () {
    final n = Notice.fromJson(fixture('notice.json'));
    expect(n.titre, 'Rapport sur les crues de 2020');
    expect(n.auteurs, ['Hama, Zeinabou']);
    expect(n.disponibilite.first.siteCode, 'BUC');
    expect(n.disponibilite, hasLength(2));
    expect(n.ressources[1].lisible, isFalse);
    expect(n.ressources[1].raison, isNotNull);
    expect(n.ressources[0].taille, 123456);
    expect(n.reservation!.reservee, isTrue);
    expect(n.reservation!.peutReserver, isFalse);
    expect(n.reservation!.rang, 1);
    expect(n.reservation!.expireLe, isNull);
  });

  test('notice vue par un anonyme', () {
    final n = Notice.fromJson(fixture('notice_anonyme.json'));
    expect(n.reservation, isNull);
    expect(n.disponibilite, isEmpty);
    expect(n.sousTitre, '');
  });

  test('champs nuls des résultats', () {
    final page = PageNotices.fromJson(fixture('catalogue.json'));
    expect(page.count, 42);
    expect(page.aSuivante, isTrue);
    final premier = page.results.first;
    expect(premier.couverture, startsWith('https://'));
    expect(premier.annee, 2019);
    final second = page.results[1];
    expect(second.couverture, isNull);
    expect(second.annee, isNull);
    expect(second.auteurs, isEmpty);
  });

  test('page sans suite', () {
    final json = fixture('catalogue.json')..['next'] = null;
    expect(PageNotices.fromJson(json).aSuivante, isFalse);
  });

  test('compte', () {
    final c = Compte.fromJson(fixture('moi.json'));
    expect(c.prets.first.echeance, DateTime(2026, 12, 20));
    expect(c.prets.first.renouvelable, isTrue);
    expect(c.reservations.first.statut, 'EN_ATTENTE');
    expect(c.historique.first.dateRetour, DateTime(2026, 10, 12));
    expect(c.motifRefus, isNull);
    expect(c.maxPrets, 3);
  });

  test('compte vide', () {
    final c = Compte.fromJson(fixture('moi_vide.json'));
    expect(c.prets, isEmpty);
    expect(c.reservations, isEmpty);
    expect(c.historique, isEmpty);
    expect(c.motifRefus, isNotNull);
    expect(c.suspenduJusqua, isNull);
  });

  test('accès, prêt, réservation, lecteur', () {
    final a = Acces.fromJson(fixture('acces.json'));
    expect((a.nature, a.expireDans, a.telechargeable), ('PDF', 300, false));
    expect(Pret.fromJson(fixture('pret.json')).renouvellements, 1);
    expect(Reservation.fromJson(fixture('reservation.json')).rang, 1);
    expect(Lecteur.fromJson(fixture('echange.json')['lecteur']).matricule, 'UDDM26001');
  });

  test('lireDate', () {
    expect(lireDate('2026-02-03'), DateTime(2026, 2, 3));
    expect(lireDate(null), isNull);
  });
}
