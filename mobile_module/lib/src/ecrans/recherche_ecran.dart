import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../erreurs.dart';
import '../fournisseurs.dart';
import '../hote.dart';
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

/// Recherche dans le catalogue : accueil de la Bibliothèque.
class RechercheEcran extends ConsumerStatefulWidget {
  const RechercheEcran({super.key});

  @override
  ConsumerState<RechercheEcran> createState() => _RechercheEcranState();
}

class _RechercheEcranState extends ConsumerState<RechercheEcran> {
  final _saisie = TextEditingController();
  Criteres _criteres = const Criteres();
  bool _suiteEnCours = false;

  @override
  void dispose() {
    _saisie.dispose();
    super.dispose();
  }

  void _chercher(Criteres c) {
    setState(() => _criteres = c);
    ref.read(rechercheProvider.notifier).chercher(c);
  }

  Future<void> _suite() async {
    setState(() => _suiteEnCours = true);
    try {
      await ref.read(rechercheProvider.notifier).chargerSuite();
    } on ErreurBibliotheque catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _suiteEnCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hote = ref.watch(hoteProvider);
    final resultats = ref.watch(rechercheProvider);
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
          child: resultats.when(
            loading: () => const Center(child: CircularProgressIndicator(semanticsLabel: 'Recherche en cours')),
            error: (e, _) => EtatErreur(e, reessayer: () => ref.read(rechercheProvider.notifier).relancer()),
            data: (r) {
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
