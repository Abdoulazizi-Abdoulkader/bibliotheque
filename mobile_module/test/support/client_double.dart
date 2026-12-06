import 'dart:async';
import 'dart:typed_data';

import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:bibliotheque_uddm/src/auth/coffre.dart';

import 'fixtures.dart';

/// Double de test du client : réponses tirées des fixtures, surchargeables par méthode, appels enregistrés.
class ClientTest implements ClientBibliotheque {
  ClientTest({this.coffre});

  final CoffreJetons? coffre;
  final List<String> appels = [];

  late FutureOr<Lecteur> Function(String code, String verificateur) surEchanger =
      (_, __) => Lecteur.fromJson(fixture('echange.json')['lecteur'] as Map<String, dynamic>);
  late FutureOr<PageNotices> Function(Map<String, Object?> criteres) surRechercher =
      (_) => PageNotices.fromJson(fixture('catalogue.json'));
  late FutureOr<Notice> Function(int id) surNotice = (_) => Notice.fromJson(fixture('notice.json'));
  late FutureOr<Acces> Function(int id) surAcces = (_) => Acces.fromJson(fixture('acces.json'));
  late FutureOr<Compte> Function() surMoi = () => Compte.fromJson(fixture('moi.json'));
  late FutureOr<Pret> Function(int id) surRenouveler = (_) => Pret.fromJson(fixture('pret.json'));
  late FutureOr<Reservation> Function(int id) surReserver = (_) => Reservation.fromJson(fixture('reservation.json'));
  late FutureOr<Reservation> Function(int id) surAnnuler =
      (_) => Reservation.fromJson(fixture('reservation.json')..['statut'] = 'ANNULEE');
  late FutureOr<Uint8List> Function(String url) surTelecharger = (_) => Uint8List.fromList([37, 80, 68, 70]);

  @override
  Future<Lecteur> echanger(String code, String verificateur) async {
    appels.add('echanger:$code:$verificateur');
    final lecteur = await surEchanger(code, verificateur);
    await coffre?.enregistrer(acces: 'a', rafraichissement: 'r', lecteur: lecteur);
    return lecteur;
  }

  @override
  Future<void> deconnecter() async {
    appels.add('deconnecter');
    await coffre?.effacer();
  }

  @override
  Future<PageNotices> rechercher(
      {String q = '', String? type, bool disponible = false, bool numerique = false, int page = 1}) async {
    appels.add('rechercher:$q:$type:$disponible:$numerique:$page');
    return surRechercher({'q': q, 'type': type, 'disponible': disponible, 'numerique': numerique, 'page': page});
  }

  @override
  Future<Notice> notice(int id) async {
    appels.add('notice:$id');
    return surNotice(id);
  }

  @override
  Future<Acces> acces(int ressourceId) async {
    appels.add('acces:$ressourceId');
    return surAcces(ressourceId);
  }

  @override
  Future<Compte> moi() async {
    appels.add('moi');
    return surMoi();
  }

  @override
  Future<Pret> renouveler(int pretId) async {
    appels.add('renouveler:$pretId');
    return surRenouveler(pretId);
  }

  @override
  Future<Reservation> reserver(int noticeId) async {
    appels.add('reserver:$noticeId');
    return surReserver(noticeId);
  }

  @override
  Future<Reservation> annulerReservation(int id) async {
    appels.add('annuler:$id');
    return surAnnuler(id);
  }

  @override
  Future<Uint8List> telecharger(String urlSignee) async {
    appels.add('telecharger:$urlSignee');
    return surTelecharger(urlSignee);
  }

  int compte(String prefixe) => appels.where((a) => a.startsWith(prefixe)).length;
}
