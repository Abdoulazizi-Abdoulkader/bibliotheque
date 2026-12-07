"""Point d'accès OAI-PMH 2.0 (`/oai/`) : les dépôts validés, en Dublin Core.

Lecture seule. Une erreur de protocole est un XML `<error>` en HTTP 200, jamais une 500.
Pagination par jeton signé (24 h) : 100 enregistrements par page.
"""

import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone as tz

from django.conf import settings
from django.core import signing
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.common.adresses import absolue

from . import dublin_core
from .models import Depot, StatutDepot, TypeDepot

OAI = "http://www.openarchives.org/OAI/2.0/"
OAI_DC = "http://www.openarchives.org/OAI/2.0/oai_dc/"
DC = "http://purl.org/dc/elements/1.1/"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
for prefixe, ns in (("", OAI), ("oai_dc", OAI_DC), ("dc", DC), ("xsi", XSI)):
    ET.register_namespace(prefixe, ns)

PAGE = 100
DUREE_JETON = 24 * 3600
SEL = "bibliotheque.oai.jeton"
SETS = {"memoires": (TypeDepot.MEMOIRE, "Mémoires"), "theses": (TypeDepot.THESE, "Thèses")}
SET_DU_TYPE = {t: spec for spec, (t, _) in SETS.items()}
FORMAT = "oai_dc"

ARGUMENTS = {
    "Identify": (set(), set()),
    "ListMetadataFormats": (set(), {"identifier"}),
    "ListSets": (set(), {"resumptionToken"}),
    "GetRecord": ({"identifier", "metadataPrefix"}, set()),
    "ListIdentifiers": ({"metadataPrefix"}, {"from", "until", "set", "resumptionToken"}),
    "ListRecords": ({"metadataPrefix"}, {"from", "until", "set", "resumptionToken"}),
}


class ErreurOai(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _q(nom, ns=OAI):
    return f"{{{ns}}}{nom}"


# Caractères interdits en XML 1.0 (un résumé copié d'un PDF peut contenir un saut de page) : retirés.
INTERDITS_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _propre(valeur) -> str:
    return INTERDITS_XML.sub("", str(valeur))


def _sous(parent, nom, texte=None, ns=OAI, **attributs):
    e = ET.SubElement(parent, _q(nom, ns), {k: _propre(v) for k, v in attributs.items()})
    if texte is not None:
        e.text = _propre(texte)
    return e


def _datestamp(d) -> str:
    return f"{d.astimezone(tz.utc):%Y-%m-%d}"


def _identifiant(depot) -> str:
    return f"oai:{settings.OAI_DOMAINE}:depot/{depot.pk}"


def _depots():
    return Depot.objects.filter(statut=StatutDepot.VALIDE, notice__isnull=False).select_related("deposant", "notice").order_by("pk")


def _depot_par_identifiant(identifiant: str):
    prefixe = f"oai:{settings.OAI_DOMAINE}:depot/"
    pk = identifiant[len(prefixe):] if identifiant.startswith(prefixe) else ""
    depot = _depots().filter(pk=int(pk)).first() if re.fullmatch(r"[0-9]{1,18}", pk) else None
    if depot is None:
        raise ErreurOai("idDoesNotExist", "Identifiant inconnu.")
    return depot


def _jour(valeur: str, nom: str) -> date:
    try:
        if len(valeur) != 10:
            raise ValueError
        return date.fromisoformat(valeur)
    except ValueError:
        raise ErreurOai("badArgument", f"« {nom} » doit être une date AAAA-MM-JJ.") from None


def _instant(jour: date) -> datetime:
    return datetime.combine(jour, time.min, tzinfo=tz.utc)


def _base_url(request) -> str:
    return absolue(request, "/")


# ─── Verbes ─────────────────────────────────────────────────────────────────

def _identify(racine, request, args):
    i = _sous(racine, "Identify")
    _sous(i, "repositoryName", "Bibliothèque numérique de l'UDDM — mémoires et thèses")
    _sous(i, "baseURL", absolue(request, request.path))
    _sous(i, "protocolVersion", "2.0")
    _sous(i, "adminEmail", settings.OAI_EMAIL_ADMIN)
    premier = _depots().order_by("modifie_le").values_list("modifie_le", flat=True).first()
    _sous(i, "earliestDatestamp", _datestamp(premier or timezone.now()))
    _sous(i, "deletedRecord", "no")
    _sous(i, "granularity", "YYYY-MM-DD")


def _list_metadata_formats(racine, request, args):
    if "identifier" in args:
        _depot_par_identifiant(args["identifier"])
    f = _sous(_sous(racine, "ListMetadataFormats"), "metadataFormat")
    _sous(f, "metadataPrefix", FORMAT)
    _sous(f, "schema", "http://www.openarchives.org/OAI/2.0/oai_dc.xsd")
    _sous(f, "metadataNamespace", OAI_DC)


def _list_sets(racine, request, args):
    if "resumptionToken" in args:
        raise ErreurOai("badResumptionToken", "Cette liste ne se pagine pas.")
    liste = _sous(racine, "ListSets")
    for spec, (_, nom) in SETS.items():
        s = _sous(liste, "set")
        _sous(s, "setSpec", spec)
        _sous(s, "setName", nom)


def _exiger_format(prefixe):
    if prefixe != FORMAT:
        raise ErreurOai("cannotDisseminateFormat", "Seul le format oai_dc est servi.")


def _entete(parent, depot):
    h = _sous(parent, "header")
    _sous(h, "identifier", _identifiant(depot))
    _sous(h, "datestamp", _datestamp(depot.modifie_le))
    _sous(h, "setSpec", SET_DU_TYPE[depot.type_document])


def _enregistrement(parent, depot, request):
    rec = _sous(parent, "record")
    _entete(rec, depot)
    dc = _sous(_sous(rec, "metadata"), "dc", ns=OAI_DC, **{
        _q("schemaLocation", XSI): f"{OAI_DC} http://www.openarchives.org/OAI/2.0/oai_dc.xsd",
    })
    for nom, valeur in dublin_core.elements(depot, base_url=_base_url(request)):
        _sous(dc, nom, valeur, ns=DC)


def _get_record(racine, request, args):
    _exiger_format(args["metadataPrefix"])
    _enregistrement(_sous(racine, "GetRecord"), _depot_par_identifiant(args["identifier"]), request)


def _critere(args) -> dict:
    """Critères d'une liste : depuis un jeton, ou depuis les arguments."""
    if "resumptionToken" in args:
        if set(args) - {"verb", "resumptionToken"}:
            raise ErreurOai("badArgument", "resumptionToken est exclusif.")
        try:
            return signing.TimestampSigner(salt=SEL).unsign_object(args["resumptionToken"], max_age=DUREE_JETON)
        except (signing.BadSignature, ValueError, TypeError):
            raise ErreurOai("badResumptionToken", "Jeton invalide ou expiré.") from None
    if "metadataPrefix" not in args:
        raise ErreurOai("badArgument", "metadataPrefix est obligatoire.")
    _exiger_format(args["metadataPrefix"])
    debut = _jour(args["from"], "from") if "from" in args else None
    fin = _jour(args["until"], "until") if "until" in args else None
    if debut and fin and debut > fin:
        raise ErreurOai("badArgument", "« from » est postérieur à « until ».")
    return {"f": debut and debut.isoformat(), "u": fin and fin.isoformat(), "s": args.get("set"), "c": 0}


def _liste(racine, request, args, *, complet: bool):
    critere = _critere(args)
    qs = _depots()
    if critere.get("f"):
        qs = qs.filter(modifie_le__gte=_instant(date.fromisoformat(critere["f"])))
    if critere.get("u"):
        qs = qs.filter(modifie_le__lt=_instant(date.fromisoformat(critere["u"]) + timedelta(days=1)))
    if critere.get("s") is not None:
        if critere["s"] not in SETS:
            raise ErreurOai("noRecordsMatch", "Ensemble inconnu.")
        qs = qs.filter(type_document=SETS[critere["s"]][0])
    total = qs.count()
    curseur = int(critere.get("c") or 0)
    page = list(qs[curseur:curseur + PAGE])
    if not page:
        if "resumptionToken" in args:
            raise ErreurOai("badResumptionToken", "Jeton hors de la liste.")
        raise ErreurOai("noRecordsMatch", "Aucun enregistrement ne répond à ces critères.")
    conteneur = _sous(racine, "ListRecords" if complet else "ListIdentifiers")
    for depot in page:
        _enregistrement(conteneur, depot, request) if complet else _entete(conteneur, depot)
    suite = curseur + len(page)
    if suite < total:
        jeton = signing.TimestampSigner(salt=SEL).sign_object({**critere, "c": suite})
        _sous(conteneur, "resumptionToken", jeton, completeListSize=total, cursor=curseur)
    elif curseur:
        _sous(conteneur, "resumptionToken", completeListSize=total, cursor=curseur)


VERBES = {
    "Identify": _identify,
    "ListMetadataFormats": _list_metadata_formats,
    "ListSets": _list_sets,
    "GetRecord": _get_record,
    "ListIdentifiers": lambda r, req, a: _liste(r, req, a, complet=False),
    "ListRecords": lambda r, req, a: _liste(r, req, a, complet=True),
}


def _lire_arguments(donnees) -> dict:
    if any(len(donnees.getlist(k)) > 1 for k in donnees):
        raise ErreurOai("badArgument", "Argument répété.")
    args = {k: donnees[k] for k in donnees}
    verbe = args.get("verb")
    if verbe not in VERBES:
        raise ErreurOai("badVerb", "Verbe absent ou inconnu.")
    obligatoires, facultatifs = ARGUMENTS[verbe]
    autres = set(args) - {"verb"}
    if "resumptionToken" in autres and verbe in ("ListIdentifiers", "ListRecords"):
        return args  # contrôlé par _critere (exclusif)
    if autres - obligatoires - facultatifs or obligatoires - autres:
        raise ErreurOai("badArgument", "Arguments invalides pour ce verbe.")
    return args


@csrf_exempt
@require_http_methods(["GET", "POST"])
def point_d_acces(request):
    racine = ET.Element(_q("OAI-PMH"), {_q("schemaLocation", XSI): f"{OAI} http://www.openarchives.org/OAI/2.0/OAI-PMH.xsd"})
    _sous(racine, "responseDate", f"{timezone.now().astimezone(tz.utc):%Y-%m-%dT%H:%M:%SZ}")
    requete = _sous(racine, "request", absolue(request, request.path))
    donnees = request.POST if request.method == "POST" else request.GET
    try:
        args = _lire_arguments(donnees)
        for k, v in args.items():
            requete.set(k, _propre(v))
        VERBES[args["verb"]](racine, request, args)
    except ErreurOai as e:
        if e.code in ("badVerb", "badArgument"):
            requete.attrib.clear()
        _sous(racine, "error", e.message, code=e.code)
    contenu = ET.tostring(racine, encoding="utf-8", xml_declaration=True)
    return HttpResponse(contenu, content_type="text/xml; charset=utf-8")
