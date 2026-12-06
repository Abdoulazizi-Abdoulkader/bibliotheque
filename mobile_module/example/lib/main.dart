import 'package:bibliotheque_uddm/bibliotheque_uddm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

/// Vrai (défaut) : client factice, sans réseau. Faux : backend de `API` (`--dart-define=API=…`).
const modeFactice = bool.fromEnvironment('MOCK_MODE', defaultValue: true);
const adresseSite = String.fromEnvironment('API', defaultValue: 'http://10.0.2.2:8000');

void main() => runApp(const AppDemo());

/// App démo : un `Navigator` simple, sans go_router, comme une app hôte pourrait le faire.
class AppDemo extends StatefulWidget {
  const AppDemo({super.key, this.client});

  /// Client imposé (tests) ; sinon factice ou dio selon `MOCK_MODE`.
  final ClientBibliotheque? client;

  @override
  State<AppDemo> createState() => _AppDemoState();
}

class _AppDemoState extends State<AppDemo> {
  final _navigateur = GlobalKey<NavigatorState>();
  final _routes = routesBibliotheque();

  late final HoteBibliotheque _hote = HoteBibliotheque(
    api: Uri.parse('$adresseSite/api/v1/'),
    site: Uri.parse(adresseSite),
    app: 'etudiant',
    fournisseur: 'escolarite',
    client: widget.client ?? (modeFactice ? ClientBibliothequeFactice() : null),
    naviguer: (_, chemin) => _navigateur.currentState!.pushNamed(chemin),
    ouvrirNavigateur: _ouvrirNavigateur,
  );

  /// En mode factice, simule le retour du courtier ; sinon montre l'adresse (pas de navigateur dans la démo).
  Future<void> _ouvrirNavigateur(Uri adresse) async {
    final navigateur = _navigateur.currentState!;
    if (modeFactice || widget.client != null) {
      if (adresse.path.startsWith('/auth/mobile/')) {
        await navigateur.pushNamed('/bibliotheque/connexion?code=demo');
      }
      return;
    }
    await showDialog<void>(
      context: navigateur.context,
      builder: (c) => AlertDialog(
        title: const Text('Ouvrir dans le navigateur'),
        content: SelectableText(adresse.toString()),
        actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('Fermer'))],
      ),
    );
  }

  Route<void>? _route(RouteSettings reglages) {
    final chemin = reglages.name ?? '/bibliotheque';
    final route = trouverRoute(_routes, chemin);
    if (route == null) return null;
    final uri = Uri.parse(chemin);
    final parametres = extraireParametres(route.chemin, uri.path)!;
    return MaterialPageRoute(
      settings: reglages,
      builder: (c) => route.construire(c, parametres, uri.queryParameters),
    );
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Bibliothèque UDDM — démo',
        navigatorKey: _navigateur,
        theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF071F3B))),
        locale: const Locale('fr'),
        supportedLocales: const [Locale('fr')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        builder: (_, navigateur) => BibliothequeScope(hote: _hote, child: navigateur!),
        initialRoute: '/bibliotheque',
        onGenerateRoute: _route,
      );
}
