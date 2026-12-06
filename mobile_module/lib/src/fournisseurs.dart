import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/client.dart';
import 'api/client_dio.dart';
import 'auth/coffre.dart';
import 'auth/session.dart';
import 'hote.dart';
import 'modeles.dart';

final Provider<CoffreJetons> coffreProvider =
    Provider<CoffreJetons>((ref) => CoffreJetons(ref.watch(hoteProvider).stockage), dependencies: [hoteProvider]);

/// À appeler à la déconnexion de l'app hôte (téléphone partagé) : jeton mis en liste noire si possible, clés effacées.
Future<void> deconnecterBibliotheque(HoteBibliotheque hote) =>
    (hote.client ?? ClientBibliothequeDio(api: hote.api, coffre: CoffreJetons(hote.stockage))).deconnecter();

final Provider<ClientBibliotheque> clientProvider = Provider<ClientBibliotheque>(
  (ref) {
    final hote = ref.watch(hoteProvider);
    return hote.client ??
        ClientBibliothequeDio(
          api: hote.api,
          coffre: ref.watch(coffreProvider),
          surSessionExpiree: () => ref.invalidate(sessionProvider),
        );
  },
  dependencies: [hoteProvider, coffreProvider],
);

final AsyncNotifierProvider<SessionNotifier, Lecteur?> sessionProvider =
    AsyncNotifierProvider<SessionNotifier, Lecteur?>(
  SessionNotifier.new,
  dependencies: [hoteProvider, coffreProvider, clientProvider, maintenantProvider],
);

/// Critères de la recherche en cours.
class Criteres {
  const Criteres({this.q = '', this.type, this.disponible = false, this.numerique = false});

  final String q;
  final String? type;
  final bool disponible;
  final bool numerique;

  Criteres copier({String? q, String? Function()? type, bool? disponible, bool? numerique}) => Criteres(
        q: q ?? this.q,
        type: type != null ? type() : this.type,
        disponible: disponible ?? this.disponible,
        numerique: numerique ?? this.numerique,
      );
}

/// Pages de résultats cumulées.
class Resultats {
  const Resultats(
      {required this.criteres,
      required this.count,
      required this.notices,
      required this.page,
      required this.aSuivante});

  final Criteres criteres;
  final int count;
  final List<NoticeResume> notices;
  final int page;
  final bool aSuivante;
}

class RechercheNotifier extends AutoDisposeAsyncNotifier<Resultats> {
  Criteres _criteres = const Criteres();

  @override
  Future<Resultats> build() => _page(_criteres, 1, const []);

  Future<Resultats> _page(Criteres c, int page, List<NoticeResume> avant) async {
    final p = await ref
        .read(clientProvider)
        .rechercher(q: c.q, type: c.type, disponible: c.disponible, numerique: c.numerique, page: page);
    return Resultats(
        criteres: c, count: p.count, notices: [...avant, ...p.results], page: page, aSuivante: p.aSuivante);
  }

  Future<void> chercher(Criteres criteres) async {
    _criteres = criteres;
    state = const AsyncLoading();
    state = await AsyncValue.guard(() => _page(criteres, 1, const []));
  }

  /// Page suivante ; une erreur laisse les résultats déjà affichés et remonte à l'appelant.
  Future<void> chargerSuite() async {
    final actuel = state.value;
    if (actuel == null || !actuel.aSuivante) return;
    state = AsyncData(await _page(actuel.criteres, actuel.page + 1, actuel.notices));
  }

  Future<void> relancer() => chercher(_criteres);
}

final AutoDisposeAsyncNotifierProvider<RechercheNotifier, Resultats> rechercheProvider =
    AsyncNotifierProvider.autoDispose<RechercheNotifier, Resultats>(RechercheNotifier.new,
        dependencies: [clientProvider]);

/// Notice vue par le lecteur courant : rechargée à la connexion et à la déconnexion (état de réservation).
final AutoDisposeFutureProviderFamily<Notice, int> noticeProvider =
    FutureProvider.autoDispose.family<Notice, int>((ref, id) async {
  await ref.watch(sessionProvider.future).catchError((_) => null);
  return ref.watch(clientProvider).notice(id);
}, dependencies: [clientProvider, sessionProvider]);

/// Compte du lecteur connecté ; recalculé à chaque changement de session.
final AutoDisposeFutureProvider<Compte> compteProvider = FutureProvider.autoDispose<Compte>((ref) async {
  await ref.watch(sessionProvider.future);
  return ref.watch(clientProvider).moi();
}, dependencies: [clientProvider, sessionProvider]);
