import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../etat.dart';

/// Écran de connexion ; sur le lien de retour du courtier, `parametres` porte sa requête.
class ConnexionEcran extends StatelessWidget {
  const ConnexionEcran({super.key, this.parametres = const {}});

  final Map<String, String> parametres;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Bibliothèque — connexion')),
        body: ConnexionPanneau(parametres: parametres, naviguerApres: true),
      );
}

/// Contenu de la connexion, réutilisé par les écrans qui exigent un lecteur.
class ConnexionPanneau extends StatefulWidget {
  const ConnexionPanneau({super.key, this.parametres = const {}, this.naviguerApres = false});

  final Map<String, String> parametres;

  /// Vrai : une fois connecté, ouvrir « Mon compte ».
  final bool naviguerApres;

  @override
  State<ConnexionPanneau> createState() => _ConnexionPanneauState();
}

class _ConnexionPanneauState extends State<ConnexionPanneau> {
  /// Lecteur au dernier rendu : son passage de nul à connecté déclenche la navigation.
  String? _avant;
  bool _premier = true;

  @override
  void initState() {
    super.initState();
    _traiterRetour();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final etat = BibliothequeScope.of(context);
    final lecteur = etat.session.lecteur?.matricule;
    final connecte = _avant == null && lecteur != null && !_premier;
    _premier = false;
    _avant = lecteur;
    if (!widget.naviguerApres || !connecte) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      // L'écran d'où l'on venait (compte, notice) se met à jour seul : y revenir plutôt qu'empiler.
      final navigateur = Navigator.of(context);
      if (navigateur.canPop()) {
        navigateur.pop();
      } else {
        etat.hote.naviguer(context, '${etat.hote.prefixe}/compte');
      }
    });
  }

  /// go_router garde la même page (clé = motif du chemin) pour un second retour du courtier : le traiter aussi.
  @override
  void didUpdateWidget(ConnexionPanneau avant) {
    super.didUpdateWidget(avant);
    if (!mapEquals(avant.parametres, widget.parametres)) _traiterRetour();
  }

  void _traiterRetour() {
    final parametres = widget.parametres;
    if (parametres.isEmpty) return;
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      if (!mounted) return;
      final session = BibliothequeScope.lire(context).session;
      await session.restauration;
      await session.terminer(parametres);
    });
  }

  @override
  Widget build(BuildContext context) {
    final etat = BibliothequeScope.of(context);
    final session = etat.session;
    final compte = etat.hote.fournisseur == 'ent' ? 'ENT UDDM' : 'eScolarité';
    final erreur = session.erreur;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text('Connectez-vous avec votre compte $compte', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 8),
        const Text(
          'La page de connexion s\'ouvre dans le navigateur, puis vous revenez ici.',
        ),
        const SizedBox(height: 24),
        if (erreur != null) ...[
          Semantics(
            liveRegion: true,
            child: Text(
              erreur.message,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
          const SizedBox(height: 16),
        ],
        if (session.enCours)
          const Center(child: CircularProgressIndicator(semanticsLabel: 'Connexion en cours'))
        else
          FilledButton(
            onPressed: session.demarrer,
            child: const Text('Se connecter'),
          ),
      ],
    );
  }
}
