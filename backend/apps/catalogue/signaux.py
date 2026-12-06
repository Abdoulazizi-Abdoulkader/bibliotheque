"""Signaux émis par le catalogue.

`exemplaires_en_rayon` : des exemplaires viennent de devenir disponibles hors du guichet
(ajout, fin de réparation, site rouvert). Émis dans la transaction de l'écriture ; la
circulation l'écoute pour servir d'abord la file des réservations. Argument : `exemplaires`.
"""

from django.dispatch import Signal

exemplaires_en_rayon = Signal()
