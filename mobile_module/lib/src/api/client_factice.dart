import 'dart:convert';
import 'dart:typed_data';

import '../auth/coffre.dart';
import '../erreurs.dart';
import '../modeles.dart';
import 'client.dart';

/// Client en mémoire, sans réseau : app démo (`MOCK_MODE`) et tests des apps hôtes.
/// Mêmes formes et mêmes codes d'erreur que l'API v1.
class ClientBibliothequeFactice implements ClientBibliotheque {
  ClientBibliothequeFactice({this.latence = const Duration(milliseconds: 300), this.coffre}) {
    _prets.add(_PretFactice(1, _notices[5], DateTime.now().add(const Duration(days: 9))));
  }

  /// Délai simulé de chaque appel.
  final Duration latence;

  /// Si fourni, l'échange y enregistre des jetons (la session survit au redémarrage de l'app démo).
  final CoffreJetons? coffre;

  static const _lecteur = Lecteur(nom: 'Aïcha Issa', categorie: 'ETUDIANT', matricule: 'UDDM26001');
  static const _parPage = 20;

  final List<_PretFactice> _prets = [];
  final List<Reservation> _reservations = [];
  int _prochainId = 100;

  final List<_NoticeFactice> _notices = [
    _NoticeFactice(1, 'Hydrologie du Niger', 'crues et étiages', ['Issa, Aïcha'], 2019, 'LIVRE', 1, 2,
        pdf: true,
        resume: 'Régime du fleuve Niger et de ses affluents, de Niamey à Gaya.',
        sujets: ['Hydrologie', 'Niger']),
    _NoticeFactice(2, 'Agronomie sahélienne', '', ['Garba, Moussa'], 2015, 'LIVRE', 0, 1),
    _NoticeFactice(3, 'Les sols du Niger', 'cartographie et fertilité', ['Hama, Zeinabou'], 2021, 'THESE', 0, 0,
        pdf: true, mode: 'TELECHARGEABLE'),
    _NoticeFactice(4, 'مقدمة في الهيدرولوجيا', '', ['الحسن، عمر'], 2018, 'LIVRE', 1, 1, langue: 'Arabe'),
    _NoticeFactice(5, 'Gestion de l\'eau à Maradi', '', ['Abdou, Salamatou'], 2023, 'MEMOIRE', 0, 0,
        pdf: true, embargo: true),
    _NoticeFactice(6, 'Revue sahélienne de géographie', '', [], 2024, 'REVUE', 0, 1),
    _NoticeFactice(7, 'Climat et agriculture au Niger', '', ['Moussa, Ibrahim'], null, 'RAPPORT', 0, 0, lien: true),
    _NoticeFactice(8, 'Introduction à la statistique', '', ['Souley, Aminatou'], 2020, 'COURS', 3, 4),
  ];

  Future<T> _apres<T>(T Function() calcul) async {
    if (latence > Duration.zero) await Future<void>.delayed(latence);
    return calcul();
  }

  _NoticeFactice _trouver(int id) => _notices.firstWhere((n) => n.id == id,
      orElse: () => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404));

  Reservation? _reservationDe(int noticeId) => _reservations.where((r) => r.noticeId == noticeId).firstOrNull;

  @override
  Future<Lecteur> echanger(String code, String verificateur) => _apres(() => _lecteur).then((l) async {
        await coffre?.enregistrer(acces: 'demo', rafraichissement: 'demo', lecteur: l);
        return l;
      });

  @override
  Future<void> deconnecter() async {
    await coffre?.effacer();
  }

  @override
  Future<PageNotices> rechercher(
          {String q = '', String? type, bool disponible = false, bool numerique = false, int page = 1}) =>
      _apres(() {
        final mots = sansAccents(q).split(RegExp(r'\s+')).where((m) => m.isNotEmpty);
        final trouvees = _notices.where((n) {
          final texte = sansAccents('${n.titre} ${n.sousTitre} ${n.auteurs.join(' ')} ${n.sujets.join(' ')}');
          return mots.every(texte.contains) &&
              (type == null || n.typeDocument == type) &&
              (!disponible || n.disponibles > 0) &&
              (!numerique || n.numerique);
        }).toList();
        final debut = (page - 1) * _parPage;
        return PageNotices(
          count: trouvees.length,
          aSuivante: trouvees.length > debut + _parPage,
          results: [for (final n in trouvees.skip(debut).take(_parPage)) n.resume_()],
        );
      });

  @override
  Future<Notice> notice(int id) => _apres(() {
        final n = _trouver(id);
        final reservation = _reservationDe(id);
        final emprunte = _prets.any((p) => p.notice.id == id);
        return n.detail(EtatReservation(
          reservee: reservation != null,
          statut: reservation?.statut,
          rang: reservation?.rang,
          peutReserver: reservation == null && !emprunte && n.total > 0 && n.disponibles == 0,
          motif: n.total == 0 ? 'Aucun exemplaire papier à réserver.' : null,
        ));
      });

  @override
  Future<Acces> acces(int ressourceId) => _apres(() {
        final n = _notices.firstWhere((n) => n.idRessource == ressourceId && !n.embargo,
            orElse: () => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404));
        if (n.lien) return const Acces(nature: 'LIEN', url: 'https://www.uddm.edu.ne/', telechargeable: false);
        return Acces(
            nature: 'PDF',
            url: 'factice://fichiers/$ressourceId',
            expireDans: 300,
            telechargeable: n.mode == 'TELECHARGEABLE');
      });

  @override
  Future<Uint8List> telecharger(String urlSignee) => _apres(() => pdfDemonstration);

  @override
  Future<Compte> moi() => _apres(() => Compte(
        nom: _lecteur.nom,
        matricule: _lecteur.matricule,
        fournisseur: 'escolarite',
        categorie: 'ETUDIANT',
        categorieLibelle: 'Étudiant',
        entite: 'Faculté des sciences agronomiques',
        maxPrets: 3,
        prets: [for (final p in _prets) p.versPret()],
        reservations: List.of(_reservations),
        historique: [
          PretRendu(
              noticeId: 8,
              titre: _notices[7].titre,
              datePret: DateTime(2026, 10, 1),
              dateRetour: DateTime(2026, 10, 12)),
        ],
      ));

  @override
  Future<Pret> renouveler(int pretId) => _apres(() {
        final p = _prets.firstWhere((p) => p.id == pretId,
            orElse: () => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404));
        if (p.renouvellements >= 1) {
          throw const ErreurBibliotheque('Nombre de renouvellements atteint.',
              code: 'renouvellements_epuises', statut: 400);
        }
        p
          ..renouvellements += 1
          ..echeance = p.echeance.add(const Duration(days: 14));
        return p.versPret();
      });

  @override
  Future<Reservation> reserver(int noticeId) => _apres(() {
        final n = _trouver(noticeId);
        if (_reservationDe(noticeId) != null) {
          throw const ErreurBibliotheque('Vous avez déjà réservé ce document.', code: 'deja_reservee', statut: 400);
        }
        if (_prets.any((p) => p.notice.id == noticeId)) {
          throw const ErreurBibliotheque('Vous avez déjà ce document en prêt.', code: 'deja_empruntee', statut: 400);
        }
        if (n.total == 0) {
          throw const ErreurBibliotheque("Ce document n'a aucun exemplaire à réserver.",
              code: 'aucun_exemplaire', statut: 400);
        }
        if (n.disponibles > 0) {
          throw const ErreurBibliotheque('Un exemplaire est disponible en rayon : empruntez-le au guichet.',
              code: 'exemplaire_disponible', statut: 400);
        }
        final r = Reservation(id: _prochainId++, noticeId: n.id, titre: n.titre, statut: 'EN_ATTENTE', rang: 1);
        _reservations.add(r);
        return r;
      });

  @override
  Future<Reservation> annulerReservation(int id) => _apres(() {
        final r = _reservations.firstWhere((r) => r.id == id,
            orElse: () => throw const ErreurBibliotheque(ErreurBibliotheque.absent, statut: 404));
        _reservations.remove(r);
        return Reservation(id: r.id, noticeId: r.noticeId, titre: r.titre, statut: 'ANNULEE');
      });
}

/// Minuscules sans accents, comme la recherche du backend.
String sansAccents(String texte) {
  const de = 'àâäáãåçéèêëíìîïñóòôöõúùûüýÿœæ';
  const vers = 'aaaaaaceeeeiiiinooooouuuuyyoa';
  final b = StringBuffer();
  for (final c in texte.toLowerCase().split('')) {
    final i = de.indexOf(c);
    b.write(i < 0 ? c : vers[i]);
  }
  return b.toString();
}

class _NoticeFactice {
  _NoticeFactice(
      this.id, this.titre, this.sousTitre, this.auteurs, this.annee, this.typeDocument, this.disponibles, this.total,
      {this.pdf = false,
      this.lien = false,
      this.embargo = false,
      this.mode = 'LECTURE_SEULE',
      this.langue = 'Français',
      this.resume = '',
      this.sujets = const []});

  final int id;
  final String titre;
  final String sousTitre;
  final List<String> auteurs;
  final int? annee;
  final String typeDocument;
  final int disponibles;
  final int total;
  final bool pdf;
  final bool lien;
  final bool embargo;
  final String mode;
  final String langue;
  final String resume;
  final List<String> sujets;

  bool get numerique => pdf || lien;
  int get idRessource => id * 10;

  static const _libelles = {
    'LIVRE': 'Livre',
    'MEMOIRE': 'Mémoire',
    'THESE': 'Thèse',
    'COURS': 'Cours',
    'REVUE': 'Revue',
    'ARTICLE': 'Article',
    'RAPPORT': 'Rapport',
  };

  NoticeResume resume_() => detail(null);

  Notice detail(EtatReservation? reservation) => Notice(
        id: id,
        titre: titre,
        sousTitre: sousTitre,
        auteurs: auteurs,
        annee: annee,
        typeDocument: typeDocument,
        typeLibelle: _libelles[typeDocument]!,
        exemplairesDisponibles: disponibles,
        exemplaires: total,
        numerique: numerique,
        langue: langue,
        resume: resume,
        sujets: sujets,
        disponibilite: total == 0
            ? const []
            : [Disponibilite(siteCode: 'BUC', site: 'BU centrale', disponibles: disponibles, total: total)],
        ressources: [
          if (pdf)
            Ressource(
              id: idRessource,
              libelle: 'Texte intégral',
              nature: 'PDF',
              mode: mode,
              taille: pdfDemonstration.length,
              lisible: !embargo,
              raison: embargo ? "Sous embargo jusqu'au 01/09/2027." : null,
            ),
          if (lien)
            Ressource(
                id: idRessource, libelle: 'Article en ligne', nature: 'LIEN', mode: 'LECTURE_SEULE', lisible: true),
        ],
        reservation: reservation,
      );
}

class _PretFactice {
  _PretFactice(this.id, this.notice, this.echeance);

  final int id;
  final _NoticeFactice notice;
  DateTime echeance;
  int renouvellements = 0;

  Pret versPret() => Pret(
        id: id,
        noticeId: notice.id,
        titre: notice.titre,
        codeBarres: 'EX000000$id',
        site: 'BU centrale',
        echeance: DateTime(echeance.year, echeance.month, echeance.day),
        renouvellements: renouvellements,
        renouvelable: renouvellements < 1,
      );
}

/// PDF d'une page « Document de démonstration », construit à la volée (décalages de la table xref exacts).
final Uint8List pdfDemonstration = () {
  final objets = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
    null, // flux de contenu
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
  ];
  const texte = 'BT /F1 24 Tf 72 760 Td (Document de d\\351monstration) Tj ET';
  final b = BytesBuilder()..add(latin1.encode('%PDF-1.4\n'));
  final decalages = <int>[];
  for (var i = 0; i < objets.length; i++) {
    decalages.add(b.length);
    final corps = objets[i] ?? '<< /Length ${texte.length} >>\nstream\n$texte\nendstream';
    b.add(latin1.encode('${i + 1} 0 obj\n$corps\nendobj\n'));
  }
  final xref = b.length;
  b.add(latin1.encode('xref\n0 ${objets.length + 1}\n0000000000 65535 f \n'));
  for (final d in decalages) {
    b.add(latin1.encode('${d.toString().padLeft(10, '0')} 00000 n \n'));
  }
  b.add(latin1.encode('trailer\n<< /Size ${objets.length + 1} /Root 1 0 R >>\nstartxref\n$xref\n%%EOF\n'));
  return b.toBytes();
}();
