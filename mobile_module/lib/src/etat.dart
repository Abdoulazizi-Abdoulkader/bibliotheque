import 'package:flutter/widgets.dart';

import 'api/client.dart';
import 'api/client_dio.dart';
import 'auth/coffre.dart';
import 'auth/session.dart';
import 'hote.dart';

/// Ce que les écrans du paquet lisent : l'hôte, le client de l'API, la session.
class EtatBibliotheque {
  EtatBibliotheque._(this.session);

  final SessionBibliotheque session;

  HoteBibliotheque get hote => session.hote;
  ClientBibliotheque get client => session.client;
}

/// À placer au-dessus des écrans du paquet (une fois, au-dessus du `Navigator` : `MaterialApp.builder`).
class BibliothequeScope extends StatefulWidget {
  const BibliothequeScope({super.key, required this.hote, this.identite, required this.child});

  final HoteBibliotheque hote;

  /// Matricule du compte connecté dans l'hôte : un lecteur de la bibliothèque d'un autre matricule est déconnecté
  /// (téléphone partagé, session de l'hôte expirée app fermée). `null` (mode factice, hôte non connecté) : aucun contrôle.
  final String? identite;
  final Widget child;

  /// État du paquet ; le widget appelant est reconstruit à chaque changement de session.
  static EtatBibliotheque of(BuildContext context) =>
      _verifier(context.dependOnInheritedWidgetOfExactType<_Inherite>());

  /// Même chose sans abonnement (`initState`, rappels).
  static EtatBibliotheque lire(BuildContext context) => _verifier(context.getInheritedWidgetOfExactType<_Inherite>());

  static EtatBibliotheque _verifier(_Inherite? i) {
    if (i == null) throw StateError('BibliothequeScope absent : envelopper les écrans du paquet.');
    return i.etat;
  }

  @override
  State<BibliothequeScope> createState() => _BibliothequeScopeState();
}

/// Sessions des `BibliothequeScope` montés, prévenues par [deconnecterBibliotheque].
final _sessions = <SessionBibliotheque>{};

/// À appeler à la déconnexion de l'app hôte (téléphone partagé) : jeton mis en liste noire si possible, clés effacées,
/// et les écrans du paquet encore ouverts reviennent à la connexion.
Future<void> deconnecterBibliotheque(HoteBibliotheque hote) async {
  final ouvertes = _sessions.where((s) => s.hote.api == hote.api).toList();
  if (ouvertes.isEmpty) {
    await (hote.client ?? ClientBibliothequeDio(api: hote.api, coffre: CoffreJetons(hote.stockage))).deconnecter();
  }
  for (final s in ouvertes) {
    await s.deconnecter();
  }
}

class _BibliothequeScopeState extends State<BibliothequeScope> {
  late EtatBibliotheque _etat;

  @override
  void initState() {
    super.initState();
    _etat = _creer(widget.hote);
  }

  EtatBibliotheque _creer(HoteBibliotheque hote) {
    final coffre = CoffreJetons(hote.stockage);
    late final SessionBibliotheque session;
    final client = hote.client ??
        ClientBibliothequeDio(api: hote.api, coffre: coffre, surSessionExpiree: () => session.restaurer());
    session = SessionBibliotheque(hote: hote, coffre: coffre, client: client)
      ..identite = widget.identite
      ..restaurer();
    _sessions.add(session);
    return EtatBibliotheque._(session);
  }

  /// Un hôte reconstruit à l'identique garde la session ; un autre serveur, client ou stockage repart de zéro.
  @override
  void didUpdateWidget(BibliothequeScope avant) {
    super.didUpdateWidget(avant);
    final a = avant.hote, b = widget.hote;
    if (a.api != b.api ||
        a.app != b.app ||
        a.fournisseur != b.fournisseur ||
        a.client != b.client ||
        a.stockage != b.stockage) {
      _fermer();
      _etat = _creer(b);
    } else {
      _etat.session.hote = b;
    }
    _etat.session.identite = widget.identite;
  }

  void _fermer() {
    _sessions.remove(_etat.session);
    _etat.session.dispose();
  }

  @override
  void dispose() {
    _fermer();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => _Inherite(etat: _etat, hote: widget.hote, child: widget.child);
}

class _Inherite extends InheritedNotifier<SessionBibliotheque> {
  _Inherite({required this.etat, required this.hote, required super.child}) : super(notifier: etat.session);

  final EtatBibliotheque etat;
  final HoteBibliotheque hote;

  @override
  bool updateShouldNotify(_Inherite avant) => avant.notifier != notifier || avant.hote != hote;
}
