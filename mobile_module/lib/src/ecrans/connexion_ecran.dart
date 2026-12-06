import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../erreurs.dart';
import '../fournisseurs.dart';
import '../hote.dart';
import '../modeles.dart';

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
class ConnexionPanneau extends ConsumerStatefulWidget {
  const ConnexionPanneau({super.key, this.parametres = const {}, this.naviguerApres = false});

  final Map<String, String> parametres;

  /// Vrai : une fois connecté, ouvrir « Mon compte ».
  final bool naviguerApres;

  @override
  ConsumerState<ConnexionPanneau> createState() => _ConnexionPanneauState();
}

class _ConnexionPanneauState extends ConsumerState<ConnexionPanneau> {
  @override
  void initState() {
    super.initState();
    _traiterRetour();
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
      await ref.read(sessionProvider.future).catchError((_) => null);
      await ref.read(sessionProvider.notifier).terminer(parametres);
    });
  }

  @override
  Widget build(BuildContext context) {
    final hote = ref.watch(hoteProvider);
    ref.listen<AsyncValue<Lecteur?>>(sessionProvider, (avant, apres) {
      if (widget.naviguerApres && avant?.value == null && apres.value != null) {
        // L'écran d'où l'on venait (compte, notice) se met à jour seul : y revenir plutôt qu'empiler.
        final navigateur = Navigator.of(context);
        if (navigateur.canPop()) {
          navigateur.pop();
        } else {
          hote.naviguer(context, '${hote.prefixe}/compte');
        }
      }
    });
    final session = ref.watch(sessionProvider);
    final compte = hote.fournisseur == 'ent' ? 'ENT UDDM' : 'eScolarité';
    final erreur = session.error;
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
              erreur is ErreurBibliotheque ? erreur.message : ErreurBibliotheque.inattendue,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
          const SizedBox(height: 16),
        ],
        if (session.isLoading)
          const Center(child: CircularProgressIndicator(semanticsLabel: 'Connexion en cours'))
        else
          FilledButton(
            onPressed: () => ref.read(sessionProvider.notifier).demarrer(),
            child: const Text('Se connecter'),
          ),
      ],
    );
  }
}
