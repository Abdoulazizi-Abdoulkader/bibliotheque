/// Formes JSON de l'API v1 (`docs/api-v1.md`). Fixtures vérifiées côté Django : `test_contrat_mobile`.
library;

typedef Json = Map<String, dynamic>;

/// `AAAA-MM-JJ` → date locale à minuit ; `null` reste `null`.
DateTime? lireDate(Object? valeur) {
  if (valeur == null) return null;
  final morceaux = (valeur as String).split('-').map(int.parse).toList();
  return DateTime(morceaux[0], morceaux[1], morceaux[2]);
}

List<T> _liste<T>(Object? valeur, T Function(Json) lire) =>
    [for (final e in (valeur as List? ?? const [])) lire(e as Json)];

List<String> _textes(Object? valeur) => [for (final e in (valeur as List? ?? const [])) e as String];

class NoticeResume {
  const NoticeResume({
    required this.id,
    required this.titre,
    this.sousTitre = '',
    this.auteurs = const [],
    this.annee,
    required this.typeDocument,
    required this.typeLibelle,
    this.couverture,
    this.exemplairesDisponibles = 0,
    this.exemplaires = 0,
    this.numerique = false,
  });

  final int id;
  final String titre;
  final String sousTitre;
  final List<String> auteurs;
  final int? annee;
  final String typeDocument;
  final String typeLibelle;
  final String? couverture;
  final int exemplairesDisponibles;
  final int exemplaires;
  final bool numerique;

  factory NoticeResume.fromJson(Json j) => NoticeResume(
        id: j['id'] as int,
        titre: j['titre'] as String,
        sousTitre: j['sous_titre'] as String? ?? '',
        auteurs: _textes(j['auteurs']),
        annee: j['annee'] as int?,
        typeDocument: j['type_document'] as String,
        typeLibelle: j['type_libelle'] as String,
        couverture: j['couverture'] as String?,
        exemplairesDisponibles: j['exemplaires_disponibles'] as int? ?? 0,
        exemplaires: j['exemplaires'] as int? ?? 0,
        numerique: j['numerique'] as bool? ?? false,
      );
}

class Disponibilite {
  const Disponibilite({required this.siteCode, required this.site, required this.disponibles, required this.total});

  final String siteCode;
  final String site;
  final int disponibles;
  final int total;

  factory Disponibilite.fromJson(Json j) => Disponibilite(
        siteCode: j['site_code'] as String,
        site: j['site'] as String,
        disponibles: j['disponibles'] as int,
        total: j['total'] as int,
      );
}

class Ressource {
  const Ressource({
    required this.id,
    required this.libelle,
    required this.nature,
    required this.mode,
    this.taille,
    required this.lisible,
    this.raison,
  });

  final int id;
  final String libelle;

  /// `PDF`, `EPUB` ou `LIEN`.
  final String nature;

  /// `LECTURE_SEULE` ou `TELECHARGEABLE`.
  final String mode;
  final int? taille;
  final bool lisible;
  final String? raison;

  factory Ressource.fromJson(Json j) => Ressource(
        id: j['id'] as int,
        libelle: j['libelle'] as String,
        nature: j['nature'] as String,
        mode: j['mode'] as String,
        taille: j['taille'] as int?,
        lisible: j['lisible'] as bool,
        raison: j['raison'] as String?,
      );
}

class EtatReservation {
  const EtatReservation({
    required this.reservee,
    this.statut,
    this.rang,
    this.expireLe,
    this.site,
    required this.peutReserver,
    this.motif,
  });

  final bool reservee;

  /// `EN_ATTENTE` ou `MISE_DE_COTE` quand `reservee`.
  final String? statut;
  final int? rang;
  final DateTime? expireLe;
  final String? site;
  final bool peutReserver;
  final String? motif;

  factory EtatReservation.fromJson(Json j) => EtatReservation(
        reservee: j['reservee'] as bool,
        statut: j['statut'] as String?,
        rang: j['rang'] as int?,
        expireLe: lireDate(j['expire_le']),
        site: j['site'] as String?,
        peutReserver: j['peut_reserver'] as bool,
        motif: j['motif'] as String?,
      );
}

class Notice extends NoticeResume {
  const Notice({
    required super.id,
    required super.titre,
    super.sousTitre,
    super.auteurs,
    super.annee,
    required super.typeDocument,
    required super.typeLibelle,
    super.couverture,
    super.exemplairesDisponibles,
    super.exemplaires,
    super.numerique,
    this.editeur = '',
    this.isbn = '',
    this.langue = '',
    this.cote = '',
    this.resume = '',
    this.sujets = const [],
    this.disponibilite = const [],
    this.ressources = const [],
    this.reservation,
  });

  final String editeur;
  final String isbn;
  final String langue;
  final String cote;
  final String resume;
  final List<String> sujets;
  final List<Disponibilite> disponibilite;
  final List<Ressource> ressources;

  /// `null` pour un anonyme.
  final EtatReservation? reservation;

  factory Notice.fromJson(Json j) {
    final r = NoticeResume.fromJson(j);
    return Notice(
      id: r.id,
      titre: r.titre,
      sousTitre: r.sousTitre,
      auteurs: r.auteurs,
      annee: r.annee,
      typeDocument: r.typeDocument,
      typeLibelle: r.typeLibelle,
      couverture: r.couverture,
      exemplairesDisponibles: r.exemplairesDisponibles,
      exemplaires: r.exemplaires,
      numerique: r.numerique,
      editeur: j['editeur'] as String? ?? '',
      isbn: j['isbn'] as String? ?? '',
      langue: j['langue'] as String? ?? '',
      cote: j['cote'] as String? ?? '',
      resume: j['resume'] as String? ?? '',
      sujets: _textes(j['sujets']),
      disponibilite: _liste(j['disponibilite'], Disponibilite.fromJson),
      ressources: _liste(j['ressources'], Ressource.fromJson),
      reservation: j['reservation'] == null ? null : EtatReservation.fromJson(j['reservation'] as Json),
    );
  }
}

class PageNotices {
  const PageNotices({required this.count, required this.aSuivante, required this.results});

  final int count;
  final bool aSuivante;
  final List<NoticeResume> results;

  factory PageNotices.fromJson(Json j) => PageNotices(
        count: j['count'] as int,
        aSuivante: j['next'] != null,
        results: _liste(j['results'], NoticeResume.fromJson),
      );
}

class Acces {
  const Acces({required this.nature, required this.url, this.expireDans, required this.telechargeable});

  final String nature;

  /// Adresse signée (300 s, au porteur) : ni journal, ni cache.
  final String url;
  final int? expireDans;
  final bool telechargeable;

  factory Acces.fromJson(Json j) => Acces(
        nature: j['nature'] as String,
        url: j['url'] as String,
        expireDans: j['expire_dans'] as int?,
        telechargeable: j['telechargeable'] as bool,
      );
}

class Lecteur {
  const Lecteur({required this.nom, required this.categorie, required this.matricule});

  final String nom;
  final String categorie;
  final String matricule;

  factory Lecteur.fromJson(Json j) => Lecteur(
        nom: j['nom'] as String,
        categorie: j['categorie'] as String,
        matricule: j['matricule'] as String,
      );

  Json toJson() => {'nom': nom, 'categorie': categorie, 'matricule': matricule};
}

class Pret {
  const Pret({
    required this.id,
    required this.noticeId,
    required this.titre,
    required this.codeBarres,
    required this.site,
    required this.echeance,
    this.joursDeRetard = 0,
    this.renouvellements = 0,
    this.renouvelable = false,
  });

  final int id;
  final int noticeId;
  final String titre;
  final String codeBarres;
  final String site;
  final DateTime echeance;
  final int joursDeRetard;
  final int renouvellements;
  final bool renouvelable;

  factory Pret.fromJson(Json j) => Pret(
        id: j['id'] as int,
        noticeId: j['notice_id'] as int,
        titre: j['titre'] as String,
        codeBarres: j['code_barres'] as String,
        site: j['site'] as String,
        echeance: lireDate(j['echeance'])!,
        joursDeRetard: j['jours_de_retard'] as int? ?? 0,
        renouvellements: j['renouvellements'] as int? ?? 0,
        renouvelable: j['renouvelable'] as bool? ?? false,
      );
}

class Reservation {
  const Reservation({
    required this.id,
    required this.noticeId,
    required this.titre,
    required this.statut,
    this.rang,
    this.site,
    this.expireLe,
  });

  final int id;
  final int noticeId;
  final String titre;

  /// `EN_ATTENTE`, `MISE_DE_COTE` ou `ANNULEE`.
  final String statut;
  final int? rang;
  final String? site;
  final DateTime? expireLe;

  factory Reservation.fromJson(Json j) => Reservation(
        id: j['id'] as int,
        noticeId: j['notice_id'] as int,
        titre: j['titre'] as String,
        statut: j['statut'] as String,
        rang: j['rang'] as int?,
        site: j['site'] as String?,
        expireLe: lireDate(j['expire_le']),
      );
}

class PretRendu {
  const PretRendu(
      {required this.noticeId, required this.titre, required this.datePret, this.dateRetour, this.perdu = false});

  final int noticeId;
  final String titre;
  final DateTime datePret;
  final DateTime? dateRetour;
  final bool perdu;

  factory PretRendu.fromJson(Json j) => PretRendu(
        noticeId: j['notice_id'] as int,
        titre: j['titre'] as String,
        datePret: lireDate(j['date_pret'])!,
        dateRetour: lireDate(j['date_retour']),
        perdu: j['perdu'] as bool? ?? false,
      );
}

class Compte {
  const Compte({
    required this.nom,
    required this.matricule,
    required this.fournisseur,
    required this.categorie,
    required this.categorieLibelle,
    this.entite = '',
    this.section = '',
    this.email = '',
    this.motifRefus,
    this.suspenduJusqua,
    required this.maxPrets,
    this.prets = const [],
    this.reservations = const [],
    this.historique = const [],
  });

  final String nom;
  final String matricule;
  final String fournisseur;
  final String categorie;
  final String categorieLibelle;
  final String entite;
  final String section;
  final String email;
  final String? motifRefus;
  final DateTime? suspenduJusqua;
  final int maxPrets;
  final List<Pret> prets;
  final List<Reservation> reservations;
  final List<PretRendu> historique;

  factory Compte.fromJson(Json j) => Compte(
        nom: j['nom'] as String,
        matricule: j['matricule'] as String,
        fournisseur: j['fournisseur'] as String,
        categorie: j['categorie'] as String,
        categorieLibelle: j['categorie_libelle'] as String,
        entite: j['entite'] as String? ?? '',
        section: j['section'] as String? ?? '',
        email: j['email'] as String? ?? '',
        motifRefus: j['motif_refus'] as String?,
        suspenduJusqua: lireDate(j['suspendu_jusqua']),
        maxPrets: j['max_prets'] as int,
        prets: _liste(j['prets'], Pret.fromJson),
        reservations: _liste(j['reservations'], Reservation.fromJson),
        historique: _liste(j['historique'], PretRendu.fromJson),
      );
}
