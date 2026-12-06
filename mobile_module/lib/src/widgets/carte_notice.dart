import 'package:flutter/material.dart';

import '../modeles.dart';

/// Un résultat de recherche.
class CarteNotice extends StatelessWidget {
  const CarteNotice(this.notice, {super.key, required this.ouvrir});

  final NoticeResume notice;
  final VoidCallback ouvrir;

  @override
  Widget build(BuildContext context) {
    final n = notice;
    final details = [
      if (n.auteurs.isNotEmpty) n.auteurs.join(' ; '),
      [n.typeLibelle, if (n.annee != null) '${n.annee}'].join(' · '),
    ];
    final disponibilite = n.exemplaires > 0
        ? '${n.exemplairesDisponibles} disponible${n.exemplairesDisponibles > 1 ? 's' : ''} sur ${n.exemplaires}'
        : null;
    return ListTile(
      title: Text(n.titre),
      subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        for (final d in details) Text(d),
        if (disponibilite != null) Text(disponibilite),
        if (n.numerique) const Text('Document en ligne'),
      ]),
      isThreeLine: true,
      onTap: ouvrir,
    );
  }
}
