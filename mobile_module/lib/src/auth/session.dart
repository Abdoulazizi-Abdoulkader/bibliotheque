import 'package:flutter/foundation.dart';

import '../api/client.dart';
import '../erreurs.dart';
import '../hote.dart';
import '../modeles.dart';
import 'coffre.dart';
import 'pkce.dart';

/// Validité d'un vérificateur stocké : au-delà, le code du courtier (60 s) est de toute façon expiré.
const dureeVerificateur = Duration(minutes: 10);

/// Lecteur connecté à la bibliothèque. Les écrans s'y abonnent par `BibliothequeScope.of`.
class SessionBibliotheque extends ChangeNotifier {
  SessionBibliotheque({required this.hote, required this.coffre, required this.client});

  /// Remplacé par `BibliothequeScope` quand l'hôte reconstruit le sien.
  HoteBibliotheque hote;
  final CoffreJetons coffre;
  final ClientBibliotheque client;

  Lecteur? _lecteur;
  bool _restauree = false;
  bool _enCours = false;
  ErreurBibliotheque? _erreur;
  int _generation = 0;
  Future<void>? _restauration;

  /// Fermée par `BibliothequeScope` : une opération encore en vol ne notifie plus personne.
  bool _fermee = false;

  /// Avancée par chaque déconnexion : un échange commencé avant n'a plus le droit de reposer son lecteur.
  int _epoque = 0;

  @override
  void notifyListeners() {
    if (!_fermee) super.notifyListeners();
  }

  @override
  void dispose() {
    _fermee = true;
    super.dispose();
  }

  Lecteur? get lecteur => _lecteur;

  String? _identite;

  /// Matricule du compte de l'hôte (`BibliothequeScope.identite`) : un lecteur d'un autre matricule est déconnecté.
  String? get identite => _identite;
  set identite(String? valeur) {
    if (valeur == _identite) return;
    _identite = valeur;
    if (_restauree) _verifierIdentite().then((_) => notifyListeners());
  }

  static String _sansEspaces(String s) => s.replaceAll(RegExp(r'\s'), '').toUpperCase();

  /// Ferme la bibliothèque ouverte sous un autre compte que celui de l'hôte.
  Future<void> _verifierIdentite() async {
    final attendu = _identite, lecteur = _lecteur;
    if (attendu == null || attendu.trim().isEmpty || lecteur == null) return;
    if (_sansEspaces(attendu) == _sansEspaces(lecteur.matricule)) return;
    await deconnecter();
    _erreur = const ErreurBibliotheque(
        "La bibliothèque était ouverte sous un autre compte que celui de l'application : connectez-vous avec le vôtre.",
        code: 'autre_lecteur');
  }

  /// Faux tant que le coffre n'a pas été relu.
  bool get restauree => _restauree;

  /// Ouverture de la connexion ou échange du code en cours.
  bool get enCours => _enCours;
  ErreurBibliotheque? get erreur => _erreur;

  /// Change à chaque changement de lecteur : les écrans rechargent alors leurs données.
  int get generation => _generation;

  /// La relecture en cours (ou finie) du coffre.
  Future<void> get restauration => _restauration ?? Future<void>.value();

  void _changerLecteur(Lecteur? lecteur) {
    if (_lecteur?.matricule != lecteur?.matricule) _generation++;
    _lecteur = lecteur;
  }

  /// Relit le coffre (démarrage, session expirée).
  Future<void> restaurer() => _restauration = () async {
        final lecteur = await coffre.rafraichissement() == null ? null : await coffre.lecteur();
        _changerLecteur(lecteur);
        _restauree = true;
        await _verifierIdentite();
        notifyListeners();
      }();

  /// Ouvre la connexion du courtier (par l'hôte s'il fournit `ouvrirConnexion`) ; le vérificateur est stocké, l'app
  /// pouvant être tuée.
  Future<void> demarrer() async {
    if (_enCours) return; // Second appui pendant l'ouverture : un seul vérificateur, un seul lien.
    _erreur = null;
    _enCours = true;
    notifyListeners();
    try {
      final verificateur = nouveauVerificateur();
      await coffre.poserVerificateur(verificateur, hote.maintenant());
      final base = hote.site.toString().endsWith('/') ? hote.site : Uri.parse('${hote.site}/');
      final defi = defiS256(verificateur);
      final adresse = base.resolve('auth/mobile/${hote.fournisseur}/').replace(queryParameters: {
        'app': hote.app,
        'code_challenge': defi,
        'code_challenge_method': 'S256',
      });
      final ouvrirConnexion = hote.ouvrirConnexion;
      if (ouvrirConnexion != null) {
        await ouvrirConnexion(adresse, defi);
      } else {
        await hote.ouvrirNavigateur(adresse);
      }
    } catch (_) {
      _erreur = const ErreurBibliotheque("Impossible d'ouvrir la connexion.", code: 'navigateur');
    } finally {
      _enCours = false;
      notifyListeners();
    }
  }

  /// Retour du courtier : `parametres` est la requête du lien (`code`, ou `erreur` et `message`).
  Future<void> terminer(Map<String, String> parametres) async {
    final erreur = parametres['erreur'];
    if (erreur != null) {
      _erreur = ErreurBibliotheque(parametres['message'] ?? 'La connexion a échoué.', code: erreur);
      notifyListeners();
      return;
    }
    final code = parametres['code'];
    if (code == null || code.isEmpty) return;
    _erreur = null;
    _enCours = true;
    notifyListeners();
    final epoque = _epoque;
    try {
      final lecteur = await _echanger(code);
      if (epoque != _epoque) {
        // Déconnecté pendant l'échange (l'hôte, sur un téléphone partagé) : les jetons tout juste écrits sont effacés.
        await client.deconnecter();
        return;
      }
      _changerLecteur(lecteur);
      _restauree = true;
      await _verifierIdentite();
    } on ErreurBibliotheque catch (e) {
      _erreur = e;
    } catch (_) {
      _erreur = const ErreurBibliotheque(ErreurBibliotheque.inattendue);
    } finally {
      _enCours = false;
      notifyListeners();
    }
  }

  Future<Lecteur> _echanger(String code) async {
    final stocke = await coffre.verificateur();
    if (stocke == null || hote.maintenant().difference(stocke.$2) > dureeVerificateur) {
      await coffre.oublierVerificateur();
      throw const ErreurBibliotheque('La connexion a expiré : recommencez.', code: 'verificateur_absent');
    }
    try {
      return await client.echanger(code, stocke.$1);
    } on ErreurBibliotheque catch (e) {
      if (e.code == 'code_invalide') {
        throw const ErreurBibliotheque("Ce lien de connexion n'est plus valable : recommencez.", code: 'code_invalide');
      }
      rethrow;
    } finally {
      await coffre.oublierVerificateur();
    }
  }

  Future<void> deconnecter() async {
    _epoque++;
    await client.deconnecter();
    _erreur = null;
    _lecteur = null;
    _generation++;
    notifyListeners();
  }
}
