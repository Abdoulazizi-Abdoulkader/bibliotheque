/// Erreur affichable telle quelle au lecteur (`message`), avec le code de l'API quand il y en a un.
class ErreurBibliotheque implements Exception {
  const ErreurBibliotheque(this.message, {this.code, this.statut});

  final String message;
  final String? code;
  final int? statut;

  static const absent = "Ce document n'est pas disponible.";
  static const reseau = 'Connexion impossible. Vérifiez votre accès à Internet, puis réessayez.';
  static const serveur = 'Le service de la bibliothèque ne répond pas. Réessayez plus tard.';
  static const sessionExpiree = 'Votre session a expiré : reconnectez-vous.';
  static const inattendue = 'Une erreur inattendue est survenue.';

  @override
  String toString() => 'ErreurBibliotheque($code, $statut) : $message';
}
