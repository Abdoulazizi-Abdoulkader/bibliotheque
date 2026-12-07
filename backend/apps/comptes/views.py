from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.common.adresses import absolue
from apps.common.journal import journaliser
from apps.common.services import ServiceError

from . import courtier, oidc
from .forms import HabilitationForm
from .habilitations import habilitation_requise, octroyer, retirer
from .models import Fournisseur, Habilitation, Lecteur, Module
from .services import synchroniser_lecteur

CLE_SUIVANT = "connexion_suivant"
CLE_FOURNISSEUR = "fournisseur_connexion"

MESSAGES_ERREUR = {
    "annule": "La connexion a été annulée.",
    "etat_invalide": "La demande de connexion a expiré ou a déjà servi. Recommencez.",
    "indisponible": "Service de connexion indisponible, réessayez plus tard.",
    "compte_refuse": (
        "Le service de connexion refuse votre identité : votre compte y est peut-être fermé. "
        "Adressez-vous à votre scolarité ou au service du personnel."
    ),
}


def _retenir_suivant(request):
    suivant = request.GET.get("next")
    if suivant:
        request.session[CLE_SUIVANT] = suivant


def _suivant_sur(request, suivant):
    if suivant and url_has_allowed_host_and_scheme(
        suivant, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return suivant
    return reverse("accueil")


def connexion(request):
    _retenir_suivant(request)
    return render(request, "comptes/connexion.html", {"fournisseurs": oidc.fournisseurs_actifs()})


def retour_oidc_url(request, fournisseur) -> str:
    return absolue(request, reverse("comptes:oidc_retour", args=[fournisseur]))


def oidc_debut(request, fournisseur):
    if not oidc.est_actif(fournisseur):
        raise Http404
    courtier.oublier(request)
    _retenir_suivant(request)
    try:
        return oidc.rediriger_vers(request, fournisseur, retour_oidc_url(request, fournisseur))
    except oidc.ErreurConnexion as e:
        messages.error(request, MESSAGES_ERREUR[e.code])
        return redirect("comptes:connexion")


def oidc_retour(request, fournisseur):
    if not oidc.est_actif(fournisseur):
        raise Http404
    mobile = courtier.reprendre(request, fournisseur)
    if mobile is not None:
        return _retour_mobile(request, fournisseur, mobile)
    try:
        lecteur = synchroniser_lecteur(fournisseur, oidc.terminer(request, fournisseur))
    except oidc.ErreurConnexion as e:
        messages.error(request, MESSAGES_ERREUR[e.code])
        return redirect("comptes:connexion")
    except ServiceError as e:
        messages.error(request, e.message)
        return redirect("comptes:connexion")
    suivant = request.session.pop(CLE_SUIVANT, None)
    login(request, lecteur, backend="django.contrib.auth.backends.ModelBackend")
    request.session[CLE_FOURNISSEUR] = fournisseur
    journaliser("connexion", acteur=lecteur, details=fournisseur, request=request)
    return redirect(_suivant_sur(request, suivant))


def _retour_mobile(request, fournisseur, mobile):
    """Fin du flux pour une app : un code vers son schéma, sans ouvrir de session web."""
    app = mobile["app"]
    try:
        lecteur = synchroniser_lecteur(fournisseur, oidc.terminer(request, fournisseur))
    except oidc.ErreurConnexion as e:
        return courtier.rediriger_vers_app(app, erreur=e.code, message=MESSAGES_ERREUR[e.code])
    except ServiceError as e:
        return courtier.rediriger_vers_app(app, erreur=e.code, message=e.message)
    code = courtier.emettre_code(lecteur, app=app, fournisseur=fournisseur, defi=mobile["defi"])
    return courtier.rediriger_vers_app(app, code=code)


class FormulaireConnexionLocale(AuthenticationForm):
    required_css_class = "requis"

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.fournisseur != Fournisseur.LOCAL:
            raise ValidationError(
                "Ce compte se connecte par l'eScolarité ou l'ENT, pas par mot de passe.", code="compte_sso"
            )


class ConnexionLocale(LoginView):
    template_name = "comptes/connexion_locale.html"
    authentication_form = FormulaireConnexionLocale

    def form_valid(self, form):
        reponse = super().form_valid(form)
        self.request.session[CLE_FOURNISSEUR] = Fournisseur.LOCAL
        journaliser("connexion", acteur=form.get_user(), details="local", request=self.request)
        return reponse


@require_POST
def deconnexion(request):
    fournisseur = request.session.get(CLE_FOURNISSEUR)
    if request.user.is_authenticated:
        journaliser("deconnexion", acteur=request.user, details=fournisseur or "", request=request)
    logout(request)
    accueil = reverse("accueil")
    if fournisseur in (Fournisseur.ESCOLARITE, Fournisseur.ENT):
        fin = oidc.url_fin_de_session(fournisseur, absolue(request, accueil))
        if fin:
            return redirect(fin)
        messages.warning(
            request,
            "Vous êtes déconnecté de la bibliothèque. Sur un ordinateur partagé, fermez le navigateur "
            "pour terminer aussi votre session eScolarité ou ENT.",
        )
    return redirect(accueil)


@habilitation_requise(Module.ADMIN_BU)
def habilitations(request):
    if request.method == "POST":
        form = HabilitationForm(request.POST)
        if form.is_valid():
            action = octroyer if form.cleaned_data["action"] == "octroyer" else retirer
            try:
                action(form.cleaned_data["lecteur"], form.cleaned_data["module"], par=request.user)
                messages.success(request, "Droits mis à jour.")
            except ServiceError as e:
                messages.error(request, e.message)
        else:
            messages.error(request, "Demande invalide.")
        return redirect("comptes:habilitations")

    q = request.GET.get("q", "").strip()
    resultats = []
    if q:
        resultats = Lecteur.objects.filter(Q(nom_complet__icontains=q) | Q(sub__icontains=q)).order_by("nom_complet")[:30]
    return render(
        request,
        "comptes/habilitations.html",
        {
            "q": q,
            "resultats": resultats,
            "habilitations": Habilitation.objects.select_related("lecteur").order_by("module", "lecteur__nom_complet"),
            "modules": Module.choices,
        },
    )
