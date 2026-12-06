import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/client.dart';
import 'api/client_dio.dart';
import 'auth/coffre.dart';
import 'auth/session.dart';
import 'hote.dart';
import 'modeles.dart';

final coffreProvider = Provider<CoffreJetons>((_) => CoffreJetons());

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

final AsyncNotifierProvider<SessionNotifier, Lecteur?> sessionProvider = AsyncNotifierProvider<SessionNotifier, Lecteur?>(
  SessionNotifier.new,
  dependencies: [hoteProvider, coffreProvider, clientProvider, maintenantProvider],
);
