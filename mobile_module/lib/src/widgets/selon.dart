import 'package:flutter/material.dart';

/// Rendu d'un chargement : sablier tant qu'il n'y a rien à montrer, données précédentes gardées pendant un
/// rechargement, erreur une fois le chargement fini.
Widget selon<T>(
  AsyncSnapshot<T> s, {
  required Widget Function(T donnees) donnees,
  required Widget Function(Object erreur) erreur,
  String chargement = 'Chargement',
}) {
  if (s.connectionState == ConnectionState.done && s.hasError) return erreur(s.error!);
  if (s.hasData) return donnees(s.data as T);
  return Center(child: CircularProgressIndicator(semanticsLabel: chargement));
}
