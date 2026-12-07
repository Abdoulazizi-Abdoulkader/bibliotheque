import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

/// Réponse simulée : statut et corps JSON (ou octets bruts).
class Reponse {
  Reponse(this.statut, [this.corps, this.octets]);
  final int statut;
  final Object? corps;
  final List<int>? octets;
}

/// Faux `HttpClientAdapter` : enregistre chaque requête et répond par `repondre`.
class AdaptateurFactice implements HttpClientAdapter {
  AdaptateurFactice(this.repondre);

  FutureOr<Reponse> Function(RequestOptions options) repondre;
  final List<RequestOptions> requetes = [];

  List<RequestOptions> vers(String chemin) => requetes.where((r) => r.uri.path.endsWith(chemin)).toList();

  @override
  Future<ResponseBody> fetch(
      RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    requetes.add(options);
    final r = await repondre(options);
    if (r.octets != null) {
      return ResponseBody.fromBytes(r.octets!, r.statut, headers: {
        Headers.contentTypeHeader: ['application/pdf'],
      });
    }
    return ResponseBody.fromString(jsonEncode(r.corps ?? {}), r.statut, headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    });
  }

  @override
  void close({bool force = false}) {}
}
