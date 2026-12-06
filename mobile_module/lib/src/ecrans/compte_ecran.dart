import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../erreurs.dart';
import '../format.dart';
import '../fournisseurs.dart';
import '../modeles.dart';
import '../widgets/bouton_action.dart';
import '../widgets/etat_erreur.dart';
import 'connexion_ecran.dart';

/// « Mon compte » : prêts, réservations, historique ; la connexion à la place si aucun lecteur.
class CompteEcran extends ConsumerWidget {
  const CompteEcran({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(sessionProvider);
    final connecte = session.value != null;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mon compte'),
        actions: [
          if (connecte)
            IconButton(
              tooltip: 'Se déconnecter',
              icon: const Icon(Icons.logout),
              onPressed: () => ref.read(sessionProvider.notifier).deconnecter(),
            ),
        ],
      ),
      body: session.isLoading && !session.hasValue
          ? const Center(child: CircularProgressIndicator(semanticsLabel: 'Chargement'))
          : connecte
              ? const _Compte()
              : const ConnexionPanneau(),
    );
  }
}

class _Compte extends ConsumerWidget {
  const _Compte();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.listen(compteProvider, (_, apres) {
      final e = apres.error;
      if (e is ErreurBibliotheque && e.code == 'session_expiree') ref.invalidate(sessionProvider);
    });
    return ref.watch(compteProvider).when(
          loading: () => const Center(child: CircularProgressIndicator(semanticsLabel: 'Chargement')),
          error: (e, _) => EtatErreur(e, reessayer: () => ref.invalidate(compteProvider)),
          data: (c) => RefreshIndicator(
            onRefresh: () => ref.refresh(compteProvider.future),
            child: _Contenu(c),
          ),
        );
  }
}

class _Contenu extends ConsumerWidget {
  const _Contenu(this.c);

  final Compte c;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);
    final client = ref.read(clientProvider);
    void message(String texte) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(texte)));
    }

    Widget section(String titre) => Padding(
          padding: const EdgeInsets.only(top: 24, bottom: 4),
          child: Semantics(header: true, child: Text(titre, style: theme.textTheme.titleMedium)),
        );

    return ListView(padding: const EdgeInsets.all(16), children: [
      Text(c.nom, style: theme.textTheme.headlineSmall),
      Text([c.categorieLibelle, if (c.entite.isNotEmpty) c.entite].join(' · ')),
      if (c.motifRefus != null || c.suspenduJusqua != null) ...[
        const SizedBox(height: 16),
        Card(
          color: theme.colorScheme.errorContainer,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (c.motifRefus != null)
                Text(c.motifRefus!, style: TextStyle(color: theme.colorScheme.onErrorContainer)),
              if (c.suspenduJusqua != null)
                Text('Suspendu jusqu\'au ${formaterDate(c.suspenduJusqua!)}',
                    style: TextStyle(color: theme.colorScheme.onErrorContainer)),
            ]),
          ),
        ),
      ],
      section('Mes prêts (${c.prets.length}/${c.maxPrets})'),
      if (c.prets.isEmpty) const Text('Aucun prêt en cours.'),
      for (final p in c.prets)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(p.titre),
          subtitle: Text(
            '${p.site} · ${p.joursDeRetard > 0 ? 'En retard de ${pluriel(p.joursDeRetard, 'jour')}' : 'À rendre le ${formaterDate(p.echeance)}'}',
            style: p.joursDeRetard > 0 ? TextStyle(color: theme.colorScheme.error) : null,
          ),
          trailing: p.renouvelable
              ? BoutonAction('Renouveler', () async {
                  await client.renouveler(p.id);
                  ref.invalidate(compteProvider);
                  message('Prêt renouvelé.');
                })
              : null,
        ),
      section('Mes réservations'),
      if (c.reservations.isEmpty) const Text('Aucune réservation.'),
      for (final r in c.reservations)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(r.titre),
          subtitle: Text(_statut(r)),
          trailing: BoutonAction('Annuler',
              secondaire: true,
              confirmer: () async =>
                  await showDialog<bool>(
                    context: context,
                    builder: (dialogue) => AlertDialog(
                      title: const Text('Annuler cette réservation ?'),
                      actions: [
                        TextButton(onPressed: () => Navigator.pop(dialogue, false), child: const Text('Non')),
                        TextButton(onPressed: () => Navigator.pop(dialogue, true), child: const Text('Oui')),
                      ],
                    ),
                  ) ==
                  true, () async {
            await client.annulerReservation(r.id);
            ref.invalidate(compteProvider);
            message('Réservation annulée.');
          }),
        ),
      section('Historique'),
      if (c.historique.isEmpty) const Text('Aucun prêt rendu.'),
      for (final h in c.historique)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(h.titre),
          subtitle: Text(h.perdu
              ? 'Déclaré perdu'
              : h.dateRetour == null
                  ? 'Emprunté le ${formaterDate(h.datePret)}'
                  : 'Rendu le ${formaterDate(h.dateRetour!)}'),
        ),
    ]);
  }

  static String _statut(Reservation r) {
    if (r.statut == 'MISE_DE_COTE') {
      final avant = r.expireLe == null ? '' : ' avant le ${formaterDate(r.expireLe!)}';
      return 'À retirer à ${r.site ?? 'la bibliothèque'}$avant';
    }
    return r.rang == null ? 'En attente' : 'En attente — rang ${r.rang}';
  }
}
