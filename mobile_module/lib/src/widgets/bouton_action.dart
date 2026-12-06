import 'package:flutter/material.dart';

import '../erreurs.dart';

/// Bouton d'une action réseau : désactivé pendant l'appel (un double appui n'envoie qu'une requête),
/// message de l'erreur en `SnackBar`.
class BoutonAction extends StatefulWidget {
  const BoutonAction(this.libelle, this.action, {super.key, this.secondaire = false});

  final String libelle;
  final Future<void> Function() action;
  final bool secondaire;

  @override
  State<BoutonAction> createState() => _BoutonActionState();
}

class _BoutonActionState extends State<BoutonAction> {
  bool _enCours = false;

  Future<void> _lancer() async {
    setState(() => _enCours = true);
    final messager = ScaffoldMessenger.maybeOf(context);
    try {
      await widget.action();
    } on ErreurBibliotheque catch (e) {
      messager?.showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      messager?.showSnackBar(const SnackBar(content: Text(ErreurBibliotheque.inattendue)));
    } finally {
      if (mounted) setState(() => _enCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final enfant = _enCours
        ? Semantics(
            label: '${widget.libelle} en cours',
            child: const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)),
          )
        : Text(widget.libelle);
    final surAppui = _enCours ? null : _lancer;
    return widget.secondaire
        ? OutlinedButton(onPressed: surAppui, child: enfant)
        : FilledButton(onPressed: surAppui, child: enfant);
  }
}
