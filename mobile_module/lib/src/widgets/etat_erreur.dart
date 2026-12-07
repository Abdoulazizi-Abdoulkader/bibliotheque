import 'package:flutter/material.dart';

import '../erreurs.dart';

/// Message d'erreur centré, annoncé aux lecteurs d'écran, avec « Réessayer » si possible.
class EtatErreur extends StatelessWidget {
  const EtatErreur(this.erreur, {super.key, this.reessayer});

  final Object erreur;
  final VoidCallback? reessayer;

  @override
  Widget build(BuildContext context) {
    final e = erreur;
    final message = e is ErreurBibliotheque ? e.message : ErreurBibliotheque.inattendue;
    final peutReessayer = reessayer != null && !(e is ErreurBibliotheque && e.statut == 404);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Semantics(liveRegion: true, child: Text(message, textAlign: TextAlign.center)),
          if (peutReessayer) ...[
            const SizedBox(height: 16),
            OutlinedButton(onPressed: reessayer, child: const Text('Réessayer')),
          ],
        ]),
      ),
    );
  }
}
