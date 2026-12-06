import 'package:flutter/material.dart';
import '../api/client.dart';
import '../erreurs.dart';
import '../etat.dart';
import '../modeles.dart';
import '../widgets/carte_notice.dart';
import '../widgets/etat_erreur.dart';

const typesDocument = {
  null: 'Tous les types',
  'LIVRE': 'Livre',
  'MEMOIRE': 'Mémoire',
  'THESE': 'Thèse',
  'COURS': 'Cours',
  'REVUE': 'Revue',
  'ARTICLE': 'Article',
  'RAPPORT': 'Rapport',
};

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

/// Recherche en cours ; seule la dernière demande fait foi (une réponse lente d'avant est ignorée).
class RechercheControleur extends ChangeNotifier {
  RechercheControleur(this.client);

  final ClientBibliotheque client;
  Criteres _criteres = const Criteres();
  int _demande = 0;
  Resultats? resultats;
  Object? erreur;
  bool chargement = false;

  Future<Resultats> _page(Criteres c, int page, List<NoticeResume> avant) async {
    final p =
        await client.rechercher(q: c.q, type: c.type, disponible: c.disponible, numerique: c.numerique, page: page);
    return Resultats(
        criteres: c, count: p.count, notices: [...avant, ...p.results], page: page, aSuivante: p.aSuivante);
  }

  Future<void> chercher(Criteres criteres) async {
    _criteres = criteres;
    final demande = ++_demande;
    chargement = true;
    erreur = null;
    resultats = null;
    notifyListeners();
    try {
      final r = await _page(criteres, 1, const []);
      if (demande == _demande) resultats = r;
    } catch (e) {
      if (demande == _demande) erreur = e;
    } finally {
      if (demande == _demande) {
        chargement = false;
        notifyListeners();
      }
    }
  }

  /// Page suivante ; une erreur laisse les résultats déjà affichés et remonte à l'appelant.
  Future<void> chargerSuite() async {
    final actuel = resultats;
    if (actuel == null || !actuel.aSuivante) return;
    final demande = _demande;
    final r = await _page(actuel.criteres, actuel.page + 1, actuel.notices);
    if (demande == _demande) {
      resultats = r;
      notifyListeners();
    }
  }

  Future<void> relancer() => chercher(_criteres);
}

/// Recherche dans le catalogue : accueil de la Bibliothèque.
class RechercheEcran extends StatefulWidget {
  const RechercheEcran({super.key});

  @override
  State<RechercheEcran> createState() => _RechercheEcranState();
}

class _RechercheEcranState extends State<RechercheEcran> {
  final _saisie = TextEditingController();
  Criteres _criteres = const Criteres();
  bool _suiteEnCours = false;
  RechercheControleur? _recherche;

  RechercheControleur get _r => _recherche!;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final client = BibliothequeScope.of(context).client;
    if (_recherche?.client != client) {
      _recherche?.dispose();
      _recherche = RechercheControleur(client)..chercher(_criteres);
    }
  }

  @override
  void dispose() {
    _saisie.dispose();
    _recherche?.dispose();
    super.dispose();
  }

  void _chercher(Criteres c) {
    setState(() => _criteres = c);
    _r.chercher(c);
  }

  Future<void> _suite() async {
    setState(() => _suiteEnCours = true);
    try {
      await _r.chargerSuite();
    } on ErreurBibliotheque catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _suiteEnCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hote = BibliothequeScope.of(context).hote;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Bibliothèque'),
        actions: [
          IconButton(
            tooltip: 'Mon compte',
            icon: const Icon(Icons.account_circle_outlined),
            onPressed: () => hote.naviguer(context, '${hote.prefixe}/compte'),
          ),
        ],
      ),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: TextField(
            controller: _saisie,
            textInputAction: TextInputAction.search,
            decoration: const InputDecoration(
              labelText: 'Rechercher',
              hintText: 'Titre, auteur, sujet…',
              prefixIcon: Icon(Icons.search),
              border: OutlineInputBorder(),
            ),
            onSubmitted: (q) => _chercher(_criteres.copier(q: q)),
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
            FilterChip(
              label: const Text('Disponible'),
              selected: _criteres.disponible,
              onSelected: (v) => _chercher(_criteres.copier(disponible: v)),
            ),
            FilterChip(
              label: const Text('En ligne'),
              selected: _criteres.numerique,
              onSelected: (v) => _chercher(_criteres.copier(numerique: v)),
            ),
            DropdownButton<String?>(
              value: _criteres.type,
              items: [for (final e in typesDocument.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
              onChanged: (t) => _chercher(_criteres.copier(type: () => t)),
            ),
          ]),
        ),
        Expanded(
          child: ListenableBuilder(
            listenable: _r,
            builder: (context, _) {
              if (_r.chargement) {
                return const Center(child: CircularProgressIndicator(semanticsLabel: 'Recherche en cours'));
              }
              if (_r.erreur != null) return EtatErreur(_r.erreur!, reessayer: _r.relancer);
              final r = _r.resultats;
              if (r == null) return const SizedBox.shrink();
              if (r.notices.isEmpty) return const Center(child: Text('Aucun résultat.'));
              return ListView.builder(
                itemCount: r.notices.length + 2,
                itemBuilder: (context, i) {
                  if (i == 0) {
                    return Padding(
                      padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                      child: Text('${r.count} résultat${r.count > 1 ? 's' : ''}'),
                    );
                  }
                  if (i == r.notices.length + 1) {
                    if (!r.aSuivante) return const SizedBox(height: 16);
                    return Padding(
                      padding: const EdgeInsets.all(16),
                      child: Center(
                        child: _suiteEnCours
                            ? const CircularProgressIndicator(semanticsLabel: 'Chargement')
                            : OutlinedButton(onPressed: _suite, child: const Text('Afficher plus')),
                      ),
                    );
                  }
                  final n = r.notices[i - 1];
                  return CarteNotice(n, ouvrir: () => hote.naviguer(context, '${hote.prefixe}/notice/${n.id}'));
                },
              );
            },
          ),
        ),
      ]),
    );
  }
}
