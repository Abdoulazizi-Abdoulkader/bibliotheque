"""Guichet de prêt et de retour (personnel de la bibliothèque).

Formulaires classiques, rechargement après chaque geste (POST puis redirection) ;
le curseur est placé par `autofocus` ; `guichet.js` empêche seulement un double envoi.
"""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import guichet, selectors, services
from .models import Pret, Suspension

PERSONNEL = ("bibliothecaire", "admin_bu")
CLE_LECTEUR = "guichet_lecteur"
JAMAIS_CONNECTE = (
    "Aucun lecteur avec ce matricule. Il faut qu'il se connecte une fois à la bibliothèque "
    "(sur un poste de la BU ou depuis son téléphone) avant de pouvoir emprunter."
)


def _lecteur_courant(request):
    pk = request.session.get(CLE_LECTEUR)
    return get_user_model().objects.filter(pk=pk).first() if pk else None


def _redirection(onglet="pret"):
    return redirect(f"{reverse('circulation:guichet')}?onglet={onglet}")


@habilitation_requise(*PERSONNEL)
def guichet_vue(request):
    contexte = {"onglet": request.GET.get("onglet", "pret"), "candidats": None}
    if request.method == "POST":
        action = request.POST.get("action", "")
        traitement = ACTIONS.get(action)
        if traitement is None:
            messages.error(request, "Action inconnue.")
            return _redirection()
        try:
            reponse = traitement(request, contexte)
        except ServiceError as e:
            messages.error(request, e.message)
            return _redirection("retour" if action == "retour" else "pret")
        if reponse is not None:
            return reponse
    lecteur = _lecteur_courant(request)
    if lecteur is not None:
        contexte.update(selectors.fiche(lecteur))
    return render(request, "circulation/guichet.html", contexte)


def _action_lecteur(request, contexte):
    candidats = guichet.identifier_lecteur(request.POST.get("code", ""))
    if not candidats:
        code = guichet.normaliser_code(request.POST.get("code", ""))
        raise ServiceError(JAMAIS_CONNECTE if code.startswith("UDDM") else "Aucun lecteur trouvé.", code="lecteur_inconnu")
    if len(candidats) == 1:
        request.session[CLE_LECTEUR] = candidats[0].pk
        return _redirection()
    request.session.pop(CLE_LECTEUR, None)
    contexte["candidats"] = candidats
    return None


def _action_choisir(request, contexte):
    lecteur = get_object_or_404(get_user_model(), pk=request.POST.get("lecteur"))
    request.session[CLE_LECTEUR] = lecteur.pk
    return _redirection()


def _action_suivant(request, contexte):
    request.session.pop(CLE_LECTEUR, None)
    return _redirection()


def _action_preter(request, contexte):
    lecteur = _lecteur_courant(request)
    if lecteur is None:
        raise ServiceError("Scannez d'abord la carte du lecteur.", code="pas_de_lecteur")
    exemplaire = guichet.identifier_exemplaire(request.POST.get("code", ""))
    pret = services.preter(exemplaire, lecteur, par=request.user)
    messages.success(request, f"Prêté : « {exemplaire.notice.titre} » ({exemplaire.code_barres}), à rendre le {pret.echeance:%d/%m/%Y}.")
    return _redirection()


def _action_retour(request, contexte):
    exemplaire = guichet.identifier_exemplaire(request.POST.get("code", ""))
    bilan = services.rendre(exemplaire, par=request.user)
    pret = bilan["pret"]
    texte = f"Retour enregistré : « {exemplaire.notice.titre} » ({exemplaire.code_barres}), prêté à {pret.lecteur}."
    if bilan["jours_de_retard"]:
        n = bilan["jours_de_retard"]
        texte += f" {n} jour{'s' if n > 1 else ''} de retard : lecteur suspendu jusqu'au {bilan['suspension'].fin:%d/%m/%Y}."
        messages.warning(request, texte)
    else:
        messages.success(request, texte)
    reservation = bilan["reservation"]
    if reservation is not None:
        messages.warning(
            request,
            f"Mettre de côté pour {reservation.lecteur} (réservation), jusqu'au {reservation.expire_le:%d/%m/%Y}.",
            extra_tags="evidence",
        )
    return _redirection("retour")


def _pret_en_cours(request):
    return get_object_or_404(Pret, pk=request.POST.get("pret"), date_retour__isnull=True)


def _action_renouveler(request, contexte):
    pret = services.renouveler(_pret_en_cours(request), par=request.user)
    messages.success(request, f"Renouvelé : {pret.exemplaire.code_barres}, à rendre le {pret.echeance:%d/%m/%Y}.")
    return _redirection()


def _action_perdu(request, contexte):
    pret = services.declarer_perdu(_pret_en_cours(request), par=request.user, motif=request.POST.get("motif", ""))
    messages.success(request, f"Exemplaire {pret.exemplaire.code_barres} déclaré perdu ; prêt clos.")
    return _redirection()


def _action_lever(request, contexte):
    suspension = get_object_or_404(Suspension, pk=request.POST.get("suspension"), levee_le__isnull=True)
    services.lever_suspension(suspension, par=request.user, motif=request.POST.get("motif", ""))
    messages.success(request, f"Suspension levée pour {suspension.lecteur}.")
    return _redirection()


ACTIONS = {
    "lecteur": _action_lecteur,
    "choisir": _action_choisir,
    "suivant": _action_suivant,
    "preter": _action_preter,
    "retour": _action_retour,
    "renouveler": _action_renouveler,
    "perdu": _action_perdu,
    "lever": _action_lever,
}
