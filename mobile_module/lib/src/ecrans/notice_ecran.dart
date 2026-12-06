import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../format.dart';
import '../fournisseurs.dart';
import '../hote.dart';
import '../modeles.dart';
import '../widgets/bouton_action.dart';
import '../widgets/etat_erreur.dart';

/// Notice d'un document : description, disponibilité par site, documents en ligne, réservation.
class NoticeEcran extends ConsumerWidget {
  const NoticeEcran({super.key, required this.id});

  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final notice = ref.watch(noticeProvider(id));
    return Scaffold(
      appBar: AppBar(title: const Text('Notice')),
      body: notice.when(
        loading: () => const Center(child: CircularProgressIndicator(semanticsLabel: 'Chargement')),
        error: (e, _) => EtatErreur(e, reessayer: () => ref.invalidate(noticeProvider(id))),
        data: (n) => _Contenu(n),
      ),
    );
  }
}

class _Contenu extends ConsumerWidget {
  const _Contenu(this.n);

  final Notice n;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hote = ref.watch(hoteProvider);
    final theme = Theme.of(context).textTheme;
    final publication = [if (n.editeur.isNotEmpty) n.editeur, if (n.annee != null) '${n.annee}'].join(', ');
    Widget section(String titre) => Padding(
          padding: const EdgeInsets.only(top: 24, bottom: 8),
          child: Semantics(header: true, child: Text(titre, style: theme.titleMedium)),
        );
    return ListView(padding: const EdgeInsets.all(16), children: [
      Semantics(header: true, child: Text(n.titre, style: theme.headlineSmall)),
      if (n.sousTitre.isNotEmpty) Text(n.sousTitre, style: theme.titleMedium),
      const SizedBox(height: 8),
      if (n.auteurs.isNotEmpty) Text(n.auteurs.join(' ; ')),
      Text([n.typeLibelle, if (publication.isNotEmpty) publication].join(' · ')),
      if (n.cote.isNotEmpty) Text('Cote : ${n.cote}'),
      if (n.isbn.isNotEmpty) Text('ISBN : ${n.isbn}'),
      if (n.sujets.isNotEmpty) Text('Sujets : ${n.sujets.join(', ')}'),
      if (n.resume.isNotEmpty) ...[section('Résumé'), Text(n.resume)],
      section('Disponibilité'),
      if (n.disponibilite.isEmpty)
        const Text('Aucun exemplaire papier.')
      else
        for (final d in n.disponibilite)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(d.site),
            subtitle: Text('${d.disponibles} disponible${d.disponibles > 1 ? 's' : ''} sur ${d.total}'),
          ),
      if (n.ressources.isNotEmpty) ...[
        section('Documents en ligne'),
        for (final r in n.ressources)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(r.libelle),
            subtitle: Text(r.lisible ? _nature(r) : (r.raison ?? 'Non consultable.')),
            trailing: r.lisible
                ? TextButton(
                    onPressed: () => hote.naviguer(context, '${hote.prefixe}/lire/${r.id}'),
                    child: Text(r.nature == 'LIEN' ? 'Ouvrir' : 'Lire'),
                  )
                : null,
          ),
      ],
      section('Réservation'),
      _Reservation(n),
    ]);
  }

  static String _nature(Ressource r) {
    final taille = r.taille == null ? '' : ', ${(r.taille! / 1000000).toStringAsFixed(1).replaceAll('.', ',')} Mo';
    return switch (r.nature) {
      'LIEN' => 'Lien externe',
      'EPUB' => 'EPUB$taille',
      _ => 'PDF$taille',
    };
  }
}

class _Reservation extends ConsumerWidget {
  const _Reservation(this.n);

  final Notice n;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hote = ref.watch(hoteProvider);
    final etat = n.reservation;
    if (etat == null) {
      return Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton(
          onPressed: () => hote.naviguer(context, '${hote.prefixe}/connexion'),
          child: const Text('Connectez-vous pour réserver'),
        ),
      );
    }
    if (etat.reservee) {
      if (etat.statut == 'MISE_DE_COTE' && etat.expireLe != null) {
        return Text('Mis de côté à ${etat.site ?? 'la bibliothèque'} jusqu\'au ${formaterDate(etat.expireLe!)}');
      }
      return Text(etat.rang == null ? 'Réservé' : 'Réservé — rang ${etat.rang}');
    }
    if (etat.peutReserver) {
      return Align(
        alignment: Alignment.centerLeft,
        child: BoutonAction('Réserver', () async {
          await ref.read(clientProvider).reserver(n.id);
          ref.invalidate(noticeProvider(n.id));
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Réservation enregistrée.')));
          }
        }),
      );
    }
    return Text(etat.motif ?? 'Un exemplaire est disponible en rayon : présentez-vous au guichet.');
  }
}
