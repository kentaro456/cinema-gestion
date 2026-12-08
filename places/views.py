"""
Page de démonstration du module « Places et disponibilités ».

Elle reprend l'écran 3 de la maquette (« Séances et disponibilités ») et permet
de voir les places bouger pendant une vente, sans attendre les modèles Séance et
Film des autres modules : les séances de démo sont identifiées par un numéro.

Réservée au mode développement (DEBUG = True) : en production, la page n'existe pas.
"""
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .exceptions import PlacesError, PlacesInsuffisantes
from .models import Disponibilite, Verrou
from .services import annuler_vente, confirmer_vente, liberer_verrou, verrouiller

# Séances fictives, d'après les exemples de la maquette :
# numéro -> (film, salle, heure, capacité, places déjà vendues)
SEANCES_DEMO = {
    9001: ("Le Comte de Monte-Cristo", "Salle 1", "16:15", 150, 94),
    9002: ("Conclave", "Salle 3", "18:40", 90, 84),
    9003: ("Dune : Deuxième partie", "Salle 2", "20:00", 150, 112),
    9004: ("Anatomie d'une chute", "Salle 1", "21:30", 150, 23),
}

# Clés en texte simple : un membre de TextChoices ne se retrouve pas par sa valeur dans un dict.
BADGES_VERROU = {
    "actif": "attente",
    "confirme": "ok",
    "libere": "neutre",
    "expire": "neutre",
    "annule": "annule",
}


def demo_seulement(vue):
    """Cache la page quand DEBUG est désactivé."""

    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        if not settings.DEBUG:
            raise Http404("Page de démonstration disponible uniquement en mode développement.")
        return vue(request, *args, **kwargs)

    return enveloppe


def _libelle(seance_id):
    if seance_id in SEANCES_DEMO:
        film, salle, heure, _, _ = SEANCES_DEMO[seance_id]
        return {"film": film, "salle": salle, "heure": heure}
    return {"film": f"Séance n°{seance_id}", "salle": "", "heure": ""}


def _pourcent(partie, total):
    return round(100 * partie / total) if total else 0


@login_required
@demo_seulement
def demo(request):
    disponibilites = list(Disponibilite.objects.order_by("seance_id"))

    seances = []
    for d in disponibilites:
        statut = d.statut
        seances.append(
            {
                "id": d.seance_id,
                **_libelle(d.seance_id),
                "capacite": d.capacite,
                "vendues": d.places_vendues,
                "en_cours": d.places_verrouillees,
                "restantes": d.places_restantes,
                "pct_vendues": _pourcent(d.places_vendues, d.capacite),
                "pct_en_cours": _pourcent(d.places_verrouillees, d.capacite),
                "statut_code": statut.value,
                "statut_libelle": statut.label,
            }
        )

    noms = {d.pk: d.seance_id for d in disponibilites}
    ventes = []
    for v in Verrou.objects.order_by("-cree_le", "-id")[:15]:
        ventes.append(
            {
                "reference": str(v.reference),
                "court": str(v.reference)[:8],
                "seance": _libelle(noms.get(v.disponibilite_id, 0))["film"],
                "nombre": v.nombre,
                "statut": v.statut,
                "statut_libelle": v.get_statut_display(),
                "badge": BADGES_VERROU[v.statut],
                "heure": v.cree_le,
            }
        )

    total_capacite = sum(s["capacite"] for s in seances)
    total_vendues = sum(s["vendues"] for s in seances)
    contexte = {
        "seances": seances,
        "ventes": ventes,
        "kpi_vendues": total_vendues,
        "kpi_remplissage": _pourcent(total_vendues, total_capacite),
        "kpi_en_cours": sum(s["en_cours"] for s in seances),
        "kpi_completes": sum(1 for s in seances if s["statut_code"] == "complete"),
        "demo_vide": not seances,
    }
    return render(request, "places/demo.html", contexte)


def _nombre(request):
    try:
        return int(request.POST.get("nombre", "1"))
    except (TypeError, ValueError):
        return 0  # sera refusé par le service avec un message clair


def _executer(request, action, message_ok):
    """Lance une opération du module et affiche le résultat dans la page."""
    try:
        resultat = action()
    except PlacesInsuffisantes as erreur:
        messages.error(request, f"Vente refusée : il ne reste que {erreur.restantes} place(s).", fail_silently=True)
    except PlacesError as erreur:
        messages.error(request, str(erreur), fail_silently=True)
    else:
        messages.success(request, message_ok(resultat), fail_silently=True)
    return redirect("places:demo")


@login_required
@demo_seulement
@require_POST
def initialiser(request):
    creees = 0
    for seance_id, (_, _, _, capacite, vendues) in SEANCES_DEMO.items():
        _, cree = Disponibilite.objects.get_or_create(
            seance_id=seance_id,
            defaults={"capacite": capacite, "places_vendues": vendues},
        )
        creees += cree
    messages.success(
        request,
        f"{creees} séance(s) de démonstration créée(s)." if creees else "Les séances de démonstration existent déjà.",
        fail_silently=True,
    )
    return redirect("places:demo")


@login_required
@demo_seulement
@require_POST
def reinitialiser(request):
    """Supprime uniquement les séances de démonstration (jamais les autres données)."""
    ids = list(SEANCES_DEMO)
    Verrou.objects.filter(disponibilite__seance_id__in=ids).delete()
    Disponibilite.objects.filter(seance_id__in=ids).delete()
    messages.success(request, "Séances de démonstration supprimées.", fail_silently=True)
    return redirect("places:demo")


@login_required
@demo_seulement
@require_POST
def encaisser(request, seance_id):
    """Vente complète : retient les places, puis confirme le paiement."""
    nombre = _nombre(request)

    def action():
        verrou = verrouiller(seance_id, nombre)
        return confirmer_vente(verrou.reference)

    return _executer(request, action, lambda v: f"Vente encaissée : {v.nombre} place(s).")


@login_required
@demo_seulement
@require_POST
def demarrer_paiement(request, seance_id):
    """Retient les places sans encore confirmer (paiement « en cours »)."""
    nombre = _nombre(request)
    return _executer(
        request,
        lambda: verrouiller(seance_id, nombre),
        lambda v: f"{v.nombre} place(s) retenue(s) pendant le paiement.",
    )


@login_required
@demo_seulement
@require_POST
def confirmer(request, reference):
    return _executer(request, lambda: confirmer_vente(reference), lambda v: f"Paiement confirmé : {v.nombre} place(s) vendue(s).")


@login_required
@demo_seulement
@require_POST
def liberer(request, reference):
    return _executer(request, lambda: liberer_verrou(reference), lambda v: f"Paiement abandonné : {v.nombre} place(s) rendue(s).")


@login_required
@demo_seulement
@require_POST
def annuler(request, reference):
    return _executer(request, lambda: annuler_vente(reference), lambda v: f"Vente annulée : {v.nombre} place(s) rendue(s).")
