import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:pdfx/pdfx.dart';

import '../erreurs.dart';
import '../etat.dart';
import '../widgets/etat_erreur.dart';

/// Lecture d'un document : adresse signée redemandée à chaque ouverture, PDF gardé en mémoire (aucun fichier écrit).
class LiseuseEcran extends StatefulWidget {
  const LiseuseEcran({super.key, required this.ressourceId, this.titre});

  final int ressourceId;
  final String? titre;

  @override
  State<LiseuseEcran> createState() => _LiseuseEcranState();
}

sealed class _Etat {}

class _Pdf extends _Etat {
  _Pdf(this.octets);
  final Uint8List octets;
}

class _Message extends _Etat {
  _Message(this.texte);
  final String texte;
}

/// Rouverte quand le lecteur change (déconnexion, expiration, autre compte) : le document affiché est toujours celui que
/// le lecteur courant a le droit de lire.
class _LiseuseEcranState extends State<LiseuseEcran> {
  Future<_Etat>? _etat;
  int? _generation;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final session = BibliothequeScope.of(context).session;
    // Avant la relecture du coffre, la génération bouge sans changement de lecteur : ne rien rouvrir.
    if (!session.restauree) {
      _etat ??= _ouvrir();
      return;
    }
    final avant = _generation;
    _generation = session.generation;
    if (_etat == null || (avant != null && avant != session.generation)) _etat = _ouvrir();
  }

  Future<_Etat> _ouvrir() async {
    final etat = BibliothequeScope.lire(context);
    await etat.session.restauration;
    final client = etat.client;
    final hote = etat.hote;
    final acces = await client.acces(widget.ressourceId);
    if (acces.nature == 'PDF') return _Pdf(await client.telecharger(acces.url));
    if (acces.nature == 'LIEN' || acces.telechargeable) {
      await hote.ouvrirNavigateur(Uri.parse(acces.url));
      if (mounted) Navigator.maybePop(context);
      return _Message('Le document s\'ouvre dans le navigateur.');
    }
    return _Message('Ce document ne se lit pas sur mobile.');
  }

  @override
  Widget build(BuildContext context) {
    final afficheur =
        BibliothequeScope.of(context).hote.afficheurPdf ?? (_, Uint8List octets) => AfficheurPdfx(octets: octets);
    return Scaffold(
      appBar: AppBar(title: Text(widget.titre ?? 'Document')),
      body: FutureBuilder<_Etat>(
        future: _etat,
        builder: (context, s) {
          if (s.hasError) {
            final e = s.error;
            return EtatErreur(
              e is ErreurBibliotheque ? e : const ErreurBibliotheque(ErreurBibliotheque.inattendue),
              reessayer: () => setState(() {
                _etat = _ouvrir();
              }),
            );
          }
          return switch (s.data) {
            null => const Center(child: CircularProgressIndicator(semanticsLabel: 'Ouverture du document')),
            _Pdf(:final octets) => afficheur(context, octets),
            _Message(:final texte) => Center(
                child: Padding(padding: const EdgeInsets.all(24), child: Text(texte, textAlign: TextAlign.center)),
              ),
          };
        },
      ),
    );
  }
}

/// Afficheur pdfx avec zoom, et « Page n sur m » annoncé seulement quand la page change.
class AfficheurPdfx extends StatefulWidget {
  const AfficheurPdfx({super.key, required this.octets});

  final Uint8List octets;

  @override
  State<AfficheurPdfx> createState() => _AfficheurPdfxState();
}

class _AfficheurPdfxState extends State<AfficheurPdfx> {
  late final PdfControllerPinch _controleur = PdfControllerPinch(document: PdfDocument.openData(widget.octets));
  int _page = 1;
  int? _total;

  @override
  void dispose() {
    _controleur.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Column(children: [
        if (_total != null)
          Padding(
            padding: const EdgeInsets.all(8),
            child: Semantics(liveRegion: true, child: Text('Page $_page sur $_total')),
          ),
        Expanded(
          child: PdfViewPinch(
            controller: _controleur,
            onDocumentLoaded: (d) => setState(() => _total = d.pagesCount),
            onPageChanged: (p) {
              if (p != _page) setState(() => _page = p);
            },
            onDocumentError: (_) => setState(() => _total = null),
          ),
        ),
      ]);
}
