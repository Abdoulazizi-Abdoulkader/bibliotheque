import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../auth/coffre.dart';
import '../erreurs.dart';
import '../modeles.dart';
import 'client.dart';

/// Client de l'API v1 par dio : jeton Bearer, rafraîchissement unique sur 401, erreurs traduites.
class ClientBibliothequeDio implements ClientBibliotheque {
  ClientBibliothequeDio({
    required Uri api,
    required this.coffre,
    Dio? dio,
    Dio? dioFichiers,
    this.surSessionExpiree,
  })  : _dio = dio ?? Dio(),
        _fichiers = dioFichiers ?? Dio() {
    final base = api.toString().endsWith('/') ? api.toString() : '$api/';
    _dio.options
      ..baseUrl = base
      ..connectTimeout = const Duration(seconds: 10)
      ..receiveTimeout = const Duration(seconds: 30);
    // Sans intercepteur : pour rafraîchir, et pour les routes `auth/*`.
    _brut = Dio(BaseOptions(
        baseUrl: base, connectTimeout: _dio.options.connectTimeout, receiveTimeout: _dio.options.receiveTimeout))
      ..httpClientAdapter = _dio.httpClientAdapter;
    _dio.interceptors.add(_Jetons(this));
    // Adresse signée, au porteur : ni authentification, ni journal.
    _fichiers.options
      ..connectTimeout = const Duration(seconds: 10)
      ..receiveTimeout = const Duration(seconds: 120)
      ..responseType = ResponseType.bytes;
  }

  final CoffreJetons coffre;
  final void Function()? surSessionExpiree;
  final Dio _dio;
  final Dio _fichiers;
  late final Dio _brut;

  Future<T> _appel<T>(Future<Response<dynamic>> Function() requete, T Function(Json) lire) async {
    try {
      final r = await requete();
      return lire(r.data as Json);
    } on DioException catch (e) {
      throw traduire(e);
    }
  }

  @override
  Future<Lecteur> echanger(String code, String verificateur) async {
    final (acces, rafraichissement, lecteur) = await _appel(
      () => _brut.post('auth/echange/', data: {'code': code, 'code_verifier': verificateur}),
      (j) => (j['access'] as String, j['refresh'] as String, Lecteur.fromJson(j['lecteur'] as Json)),
    );
    await coffre.enregistrer(acces: acces, rafraichissement: rafraichissement, lecteur: lecteur);
    return lecteur;
  }

  @override
  Future<void> deconnecter() async {
    try {
      final rafraichissement = await coffre.rafraichissement();
      final acces = await coffre.acces();
      if (rafraichissement != null) {
        await _brut.post('auth/deconnexion/',
            data: {'refresh': rafraichissement}, options: Options(headers: {'Authorization': 'Bearer $acces'}));
      }
    } catch (_) {
      // La déconnexion locale ne dépend pas du serveur.
    } finally {
      await coffre.effacer();
    }
  }

  @override
  Future<PageNotices> rechercher(
          {String q = '', String? type, bool disponible = false, bool numerique = false, int page = 1}) =>
      _appel(
        () => _dio.get('catalogue/', queryParameters: {
          if (q.trim().isNotEmpty) 'q': q.trim(),
          if (type != null && type.isNotEmpty) 'type': type,
          if (disponible) 'disponible': '1',
          if (numerique) 'numerique': '1',
          if (page > 1) 'page': '$page',
        }),
        PageNotices.fromJson,
      );

  @override
  Future<Notice> notice(int id) => _appel(() => _dio.get('notices/$id/'), Notice.fromJson);

  @override
  Future<Acces> acces(int ressourceId) => _appel(() => _dio.get('ressources/$ressourceId/acces/'), Acces.fromJson);

  @override
  Future<Compte> moi() => _appel(() => _dio.get('moi/'), Compte.fromJson);

  @override
  Future<Pret> renouveler(int pretId) => _appel(() => _dio.post('prets/$pretId/renouveler/'), Pret.fromJson);

  @override
  Future<Reservation> reserver(int noticeId) =>
      _appel(() => _dio.post('notices/$noticeId/reserver/'), Reservation.fromJson);

  @override
  Future<Reservation> annulerReservation(int id) =>
      _appel(() => _dio.post('reservations/$id/annuler/'), Reservation.fromJson);

  @override
  Future<Uint8List> telecharger(String urlSignee) async {
    try {
      final r = await _fichiers.get<List<int>>(urlSignee);
      return Uint8List.fromList(r.data ?? const []);
    } on DioException catch (e) {
      throw traduire(e);
    }
  }

  Future<String?> _rafraichir() async {
    final rafraichissement = await coffre.rafraichissement();
    if (rafraichissement == null) return null;
    try {
      final r = await _brut.post('auth/rafraichir/', data: {'refresh': rafraichissement});
      final acces = (r.data as Json)['access'] as String;
      await coffre.enregistrer(acces: acces, rafraichissement: rafraichissement);
      return acces;
    } on DioException catch (e) {
      if (e.response?.statusCode == 401) return null;
      rethrow;
    }
  }

  Future<void> _sessionExpiree() async {
    await coffre.effacer();
    surSessionExpiree?.call();
  }
}

/// Traduit une erreur dio en message pour le lecteur.
ErreurBibliotheque traduire(DioException e) {
  if (e.error is ErreurBibliotheque) return e.error as ErreurBibliotheque;
  final r = e.response;
  if (r == null) return const ErreurBibliotheque(ErreurBibliotheque.reseau, code: 'reseau');
  final statut = r.statusCode ?? 0;
  final corps = r.data is Map ? r.data as Map : const {};
  if (statut == 400) {
    return ErreurBibliotheque(corps['detail'] as String? ?? ErreurBibliotheque.inattendue,
        code: corps['code'] as String?, statut: 400);
  }
  if (statut == 401) {
    return const ErreurBibliotheque(ErreurBibliotheque.sessionExpiree, code: 'session_expiree', statut: 401);
  }
  if (statut == 404) return const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404);
  if (statut >= 500) return ErreurBibliotheque(ErreurBibliotheque.serveur, code: 'serveur', statut: statut);
  return ErreurBibliotheque(ErreurBibliotheque.inattendue, statut: statut);
}

/// File d'attente : une seule requête traite un 401 à la fois, donc un seul rafraîchissement.
class _Jetons extends QueuedInterceptor {
  _Jetons(this.client);

  final ClientBibliothequeDio client;

  @override
  Future<void> onRequest(RequestOptions options, RequestInterceptorHandler handler) async {
    final acces = await client.coffre.acces();
    if (acces != null) options.headers['Authorization'] = 'Bearer $acces';
    handler.next(options);
  }

  @override
  Future<void> onError(DioException err, ErrorInterceptorHandler handler) async {
    if (err.response?.statusCode != 401 || err.requestOptions.extra['rejouee'] == true) {
      return handler.next(err);
    }
    try {
      final utilise = err.requestOptions.headers['Authorization'];
      var acces = await client.coffre.acces();
      // Déjà rafraîchi par une requête précédente de la file : rejouer avec le nouveau jeton.
      if (acces == null || 'Bearer $acces' == utilise) acces = await client._rafraichir();
      if (acces == null) {
        await client._sessionExpiree();
        return handler.reject(DioException(
          requestOptions: err.requestOptions,
          response: err.response,
          error: const ErreurBibliotheque(ErreurBibliotheque.sessionExpiree, code: 'session_expiree', statut: 401),
        ));
      }
      final options = err.requestOptions.copyWith(
        headers: {...err.requestOptions.headers, 'Authorization': 'Bearer $acces'},
        extra: {...err.requestOptions.extra, 'rejouee': true},
      );
      handler.resolve(await client._brut.fetch<dynamic>(options));
    } on DioException catch (e) {
      handler.reject(e);
    }
  }
}
