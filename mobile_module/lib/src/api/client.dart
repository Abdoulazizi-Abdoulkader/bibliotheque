import 'dart:typed_data';

import '../modeles.dart';

/// Routes de l'API v1 utilisées par les écrans (`docs/api-v1.md`). Toute erreur est une `ErreurBibliotheque`.
abstract interface class ClientBibliotheque {
  /// Échange le code du courtier, enregistre les jetons et rend le lecteur connecté.
  Future<Lecteur> echanger(String code, String verificateur);

  /// Met le jeton en liste noire si possible, puis efface les jetons quoi qu'il arrive.
  Future<void> deconnecter();

  Future<PageNotices> rechercher(
      {String q = '', String? type, bool disponible = false, bool numerique = false, int page = 1});

  Future<Notice> notice(int id);

  /// Adresse signée d'un document : à redemander à chaque ouverture.
  Future<Acces> acces(int ressourceId);

  Future<Compte> moi();

  Future<Pret> renouveler(int pretId);

  Future<Reservation> reserver(int noticeId);

  Future<Reservation> annulerReservation(int id);

  /// Octets d'un fichier à son adresse signée (sans en-tête d'authentification).
  Future<Uint8List> telecharger(String urlSignee);
}
