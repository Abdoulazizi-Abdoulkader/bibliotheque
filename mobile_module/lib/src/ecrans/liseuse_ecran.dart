import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:pdfx/pdfx.dart';

import '../erreurs.dart';
import '../fournisseurs.dart';
import '../hote.dart';
import '../widgets/etat_erreur.dart';

/// Affiche un PDF reçu en octets.
typedef AfficheurPdf = Widget Function(BuildContext context, Uint8List octets);

/// Afficheur par défaut (pdfx) ; surchargeable, pdfx exigeant la plate-forme (tests de widget, bureau Linux).
final afficheurPdfProvider = Provider<AfficheurPdf>((_) => (_, octets) => AfficheurPdfx(octets: octets));

/// Lecture d'un document : adresse signée redemandée à chaque ouverture, PDF gardé en mémoire (aucun fichier écrit).
class LiseuseEcran extends ConsumerStatefulWidget {
  const LiseuseEcran({super.key, required this.ressourceId, this.titre});

  final int ressourceId;
  final String? titre;

  @override
  ConsumerState<LiseuseEcran> createState() => _LiseuseEcranState();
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

class _LiseuseEcranState extends ConsumerState<LiseuseEcran> {
  late Future<_Etat> _etat;

  @override
  void initState() {
    super.initState();
    _etat = _ouvrir();
  }

  Future<_Etat> _ouvrir() async {
    final client = ref.read(clientProvider);
    final hote = ref.read(hoteProvider);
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
    final afficheur = ref.watch(afficheurPdfProvider);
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
