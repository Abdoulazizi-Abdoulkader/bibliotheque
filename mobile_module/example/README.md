# App démo de `bibliotheque_uddm`

```bash
flutter run                                   # mode factice (défaut) : aucune donnée réseau
flutter run --dart-define=MOCK_MODE=false --dart-define=API=http://10.0.2.2:8000   # backend local (émulateur Android)
flutter test
```

En mode factice, « Se connecter » simule le retour du courtier (`/bibliotheque/connexion?code=demo`).
