import 'package:flutter/material.dart';

import '../etat.dart';
import '../format.dart';
import '../modeles.dart';
import '../widgets/bouton_action.dart';
import '../widgets/etat_erreur.dart';
import '../widgets/selon.dart';

/// Notice d'un document : description, disponibilité par site, documents en ligne, réservation.
class NoticeEcran extends StatefulWidget {
  const NoticeEcran({super.key, required this.id});

  final int id;

  @override
  State<NoticeEcran> createState() => _NoticeEcranState();
}

/// Rechargée à la connexion et à la déconnexion (l'état de réservation dépend du lecteur).
class _NoticeEcranState extends State<NoticeEcran> {
  Future<Notice>? _notice;
  int? _generation;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final generation = BibliothequeScope.of(context).session.generation;
    if (generation != _generation) {
      _generation = generation;
      _notice = _charger();
    }
  }

  Future<Notice> _charger() async {
    final etat = BibliothequeScope.lire(context);
    await etat.session.restauration;
    return etat.client.notice(widget.id);
  }

  void _recharger() => setState(() {
        _notice = _charger();
      });

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Notice')),
        body: FutureBuilder<Notice>(
          future: _notice,
          builder: (context, s) =>
              selon(s, erreur: (e) => EtatErreur(e, reessayer: _recharger), donnees: (n) => _Contenu(n, _recharger)),
        ),
      );
}

class _Contenu extends StatelessWidget {
  const _Contenu(this.n, this.recharger);

  final Notice n;
  final VoidCallback recharger;

  @override
  Widget build(BuildContext context) {
    final hote = BibliothequeScope.of(context).hote;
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
      _Reservation(n, recharger),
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

class _Reservation extends StatelessWidget {
  const _Reservation(this.n, this.recharger);

  final Notice n;
  final VoidCallback recharger;

  @override
  Widget build(BuildContext context) {
    final bibliotheque = BibliothequeScope.of(context);
    final hote = bibliotheque.hote;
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
          await bibliotheque.client.reserver(n.id);
          recharger();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Réservation enregistrée.')));
          }
        }),
      );
    }
    return Text(etat.motif ?? 'Un exemplaire est disponible en rayon : présentez-vous au guichet.');
  }
}
