import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter_test/flutter_test.dart';

Future<ErreurBibliotheque> erreur(Future<Object?> appel) async {
  try {
    await appel;
  } on ErreurBibliotheque catch (e) {
    return e;
  }
  fail('aucune erreur');
}

void main() {
  late ClientBibliothequeFactice c;

  setUp(() => c = ClientBibliothequeFactice(latence: Duration.zero));

  test('recherche sans accents ni casse, filtres, pagination', () async {
    final p = await c.rechercher(q: 'NIGER');
    expect(p.results, isNotEmpty);
    expect(p.results.every((n) => '${n.titre} ${n.auteurs}'.toLowerCase().contains('niger')), isTrue);
    expect((await c.rechercher(q: 'etiages')).results.single.sousTitre, contains('étiages'));
    expect((await c.rechercher(numerique: true)).results.every((n) => n.numerique), isTrue);
    expect((await c.rechercher(type: 'THESE')).results.every((n) => n.typeDocument == 'THESE'), isTrue);
    final tout = await c.rechercher();
    expect(tout.count, 8);
    expect(tout.aSuivante, isFalse);
  });

  test('mêmes codes d\'erreur que l\'API', () async {
    final page = await c.rechercher();
    final enRayon = page.results.firstWhere((n) => n.exemplairesDisponibles > 0);
    expect((await erreur(c.reserver(enRayon.id))).code, 'exemplaire_disponible');
    final empruntes = (await c.moi()).prets.map((p) => p.noticeId);
    final reservable =
        page.results.firstWhere((n) => n.exemplaires > 0 && n.exemplairesDisponibles == 0 && !empruntes.contains(n.id));
    final r = await c.reserver(reservable.id);
    expect(r.statut, 'EN_ATTENTE');
    expect((await erreur(c.reserver(reservable.id))).code, 'deja_reservee');
    expect((await c.notice(reservable.id)).reservation!.reservee, isTrue);
    expect((await c.moi()).reservations.map((x) => x.id), contains(r.id));
    await c.annulerReservation(r.id);
    expect((await c.moi()).reservations, isEmpty);
    expect((await erreur(c.annulerReservation(r.id))).statut, 404);

    final pret = (await c.moi()).prets.first;
    expect((await erreur(c.reserver(pret.noticeId))).code, 'deja_empruntee');
    expect((await c.notice(pret.noticeId)).reservation!.peutReserver, isFalse);
    await c.renouveler(pret.id);
    expect((await erreur(c.renouveler(pret.id))).code, 'renouvellements_epuises');
    expect((await erreur(c.notice(9999))).statut, 404);
  });

  test('un PDF de démonstration lisible', () async {
    final page = await c.rechercher(numerique: true);
    final notice = await c.notice(page.results.first.id);
    final ressource = notice.ressources.firstWhere((r) => r.nature == 'PDF');
    final acces = await c.acces(ressource.id);
    final octets = await c.telecharger(acces.url);
    expect(String.fromCharCodes(octets.take(5)), '%PDF-');
    expect(String.fromCharCodes(octets).trimRight(), endsWith('%%EOF'));
  });

  test('une notice en arabe', () async {
    final page = await c.rechercher();
    final ids = page.results.map((n) => n.id);
    final langues = [for (final id in ids) (await c.notice(id)).langue];
    expect(langues, contains('Arabe'));
  });
}
