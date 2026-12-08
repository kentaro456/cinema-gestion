"""
Opérations sur les places d'une séance. C'est la seule porte d'entrée que les
autres modules (billetterie, séances) doivent utiliser : ils n'écrivent jamais
directement dans les compteurs.

Accès concurrent
----------------
Plusieurs caisses peuvent vendre la même séance au même instant. On évite donc
le schéma « lire le compteur, tester en Python, écrire » (deux caisses lisent
« 1 place restante » et vendent toutes les deux). Chaque changement est UN SEUL
UPDATE conditionnel, que la base exécute de façon atomique :

    UPDATE disponibilite
       SET places_verrouillees = places_verrouillees + n
     WHERE seance_id = ... AND capacite >= places_vendues + places_verrouillees + n

Si la condition n'est plus vraie, 0 ligne est modifiée et l'on refuse la vente.
Ce motif ne dépend pas de `select_for_update()` (sans effet sous SQLite) et
fonctionne sous SQLite comme sous PostgreSQL. Les changements d'état d'un
verrou suivent la même logique (UPDATE ... WHERE statut = 'actif'), ce qui
empêche de confirmer ou d'annuler deux fois la même vente.

Fonctions principales
---------------------
    creer_disponibilite(seance_id, capacite)
    ajuster_capacite(seance_id, capacite)
    etat_des_places(seance_id)
    verrouiller(seance_id, nombre)        début d'un encaissement  (RG05, RG07)
    confirmer_vente(reference)            paiement confirmé        (RG07)
    liberer_verrou(reference)             paiement abandonné ou refusé
    annuler_vente(reference)              annulation d'une vente encaissée
    liberer_verrous_expires()             nettoyage des paiements jamais terminés
"""
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .exceptions import (
    CapaciteInvalide,
    DisponibiliteIntrouvable,
    NombreInvalide,
    PlacesInsuffisantes,
    VerrouInvalide,
)
from .models import Disponibilite, Verrou

# Durée pendant laquelle des places restent retenues pendant un paiement.
DUREE_VERROU_PAR_DEFAUT = timedelta(minutes=5)


# --------------------------------------------------------------------------
# Outils internes
# --------------------------------------------------------------------------

def _verifier_nombre(nombre):
    # bool est un sous-type de int : on l'écarte explicitement.
    if isinstance(nombre, bool) or not isinstance(nombre, int) or nombre < 1:
        raise NombreInvalide("Le nombre de places doit être un entier supérieur ou égal à 1.")


def _verrou_invalide(reference, attendu):
    """Construit l'erreur adaptée quand la transition d'état d'un verrou échoue."""
    verrou = Verrou.objects.filter(reference=reference).first()
    if verrou is None:
        return VerrouInvalide(f"Verrou {reference} introuvable.")
    return VerrouInvalide(
        f"Opération impossible : le verrou {reference} est « {verrou.get_statut_display()} » "
        f"(état attendu : {attendu})."
    )


def _tenter_verrou(seance_id, nombre, duree):
    """Retient `nombre` places si possible. Renvoie le Verrou, ou None s'il n'y a pas la place."""
    with transaction.atomic():
        maintenant = timezone.now()
        modifiees = Disponibilite.objects.filter(
            seance_id=seance_id,
            capacite__gte=F("places_vendues") + F("places_verrouillees") + nombre,
        ).update(
            places_verrouillees=F("places_verrouillees") + nombre,
            mis_a_jour_le=maintenant,
        )
        if modifiees == 0:
            return None
        disponibilite = Disponibilite.objects.get(seance_id=seance_id)
        return Verrou.objects.create(
            disponibilite=disponibilite,
            nombre=nombre,
            cree_le=maintenant,
            expire_le=maintenant + duree,
        )


def _terminer_verrou_actif(reference, statut_final):
    """Verrou actif -> libéré ou expiré, et rend les places."""
    with transaction.atomic():
        maintenant = timezone.now()
        modifies = Verrou.objects.filter(
            reference=reference, statut=Verrou.Statut.ACTIF
        ).update(statut=statut_final, termine_le=maintenant)
        if modifies == 0:
            raise _verrou_invalide(reference, "actif")
        verrou = Verrou.objects.get(reference=reference)
        Disponibilite.objects.filter(pk=verrou.disponibilite_id).update(
            places_verrouillees=F("places_verrouillees") - verrou.nombre,
            mis_a_jour_le=maintenant,
        )
    return verrou


# --------------------------------------------------------------------------
# Capacité
# --------------------------------------------------------------------------

def creer_disponibilite(seance_id, capacite):
    """
    Ouvre les compteurs d'une séance (à appeler à la création de la séance,
    avec la capacité de sa salle). Sans effet si la séance existe déjà.
    """
    if isinstance(capacite, bool) or not isinstance(capacite, int) or capacite < 0:
        raise CapaciteInvalide("La capacité doit être un entier positif ou nul.")
    disponibilite, _ = Disponibilite.objects.get_or_create(
        seance_id=seance_id, defaults={"capacite": capacite}
    )
    return disponibilite


def ajuster_capacite(seance_id, capacite):
    """
    Change la capacité (ex. séance déplacée dans une autre salle).
    Refusé si elle devient inférieure aux places déjà vendues ou retenues.
    """
    if isinstance(capacite, bool) or not isinstance(capacite, int) or capacite < 0:
        raise CapaciteInvalide("La capacité doit être un entier positif ou nul.")
    with transaction.atomic():
        modifiees = Disponibilite.objects.filter(
            seance_id=seance_id,
            places_vendues__lte=capacite - F("places_verrouillees"),
        ).update(capacite=capacite, mis_a_jour_le=timezone.now())
        if modifiees == 0:
            if not Disponibilite.objects.filter(seance_id=seance_id).exists():
                raise DisponibiliteIntrouvable(f"Séance {seance_id} : aucune disponibilité.")
            raise CapaciteInvalide(
                "Capacité inférieure aux places déjà vendues ou en cours de vente."
            )
    return Disponibilite.objects.get(seance_id=seance_id)


def etat_des_places(seance_id):
    """Renvoie la Disponibilite à jour (capacité, vendues, verrouillées, restantes...)."""
    try:
        return Disponibilite.objects.get(seance_id=seance_id)
    except Disponibilite.DoesNotExist:
        raise DisponibiliteIntrouvable(f"Séance {seance_id} : aucune disponibilité.") from None


# --------------------------------------------------------------------------
# Vente : verrouiller -> confirmer (ou libérer) -> éventuellement annuler
# --------------------------------------------------------------------------

def verrouiller(seance_id, nombre, duree=DUREE_VERROU_PAR_DEFAUT):
    """
    Début d'un encaissement : retient `nombre` places (règle RG05).

    Lève PlacesInsuffisantes si la séance n'a plus assez de places. Si des
    paiements abandonnés ont dépassé leur délai, ils sont d'abord libérés,
    puis on réessaie une fois.
    """
    _verifier_nombre(nombre)

    verrou = _tenter_verrou(seance_id, nombre, duree)
    if verrou is None:
        liberer_verrous_expires(seance_id=seance_id)
        verrou = _tenter_verrou(seance_id, nombre, duree)
    if verrou is None:
        disponibilite = etat_des_places(seance_id)  # lève DisponibiliteIntrouvable si besoin
        raise PlacesInsuffisantes(nombre, max(disponibilite.places_restantes, 0))
    return verrou


def confirmer_vente(reference):
    """
    Paiement confirmé : les places retenues deviennent des places vendues (RG07 :
    à appeler AVANT d'imprimer les billets).

    Un verrou encore « actif » est confirmé même si son délai est dépassé mais
    qu'il n'a pas encore été nettoyé : le client a peut-être déjà payé, et
    refuser le billet serait pire que de le lui donner.
    """
    with transaction.atomic():
        maintenant = timezone.now()
        modifies = Verrou.objects.filter(
            reference=reference, statut=Verrou.Statut.ACTIF
        ).update(statut=Verrou.Statut.CONFIRME, termine_le=maintenant)
        if modifies == 0:
            raise _verrou_invalide(reference, "actif")
        verrou = Verrou.objects.get(reference=reference)
        Disponibilite.objects.filter(pk=verrou.disponibilite_id).update(
            places_verrouillees=F("places_verrouillees") - verrou.nombre,
            places_vendues=F("places_vendues") + verrou.nombre,
            mis_a_jour_le=maintenant,
        )
    return verrou


def liberer_verrou(reference):
    """Paiement abandonné ou refusé : rend les places retenues."""
    return _terminer_verrou_actif(reference, Verrou.Statut.LIBERE)


def annuler_vente(reference):
    """
    Annule une vente déjà encaissée (bouton « Annuler la vente ») : rend toutes
    ses places. Ne peut être faite qu'une seule fois par vente.
    """
    with transaction.atomic():
        maintenant = timezone.now()
        modifies = Verrou.objects.filter(
            reference=reference, statut=Verrou.Statut.CONFIRME
        ).update(statut=Verrou.Statut.ANNULE, termine_le=maintenant)
        if modifies == 0:
            raise _verrou_invalide(reference, "confirmé")
        verrou = Verrou.objects.get(reference=reference)
        Disponibilite.objects.filter(pk=verrou.disponibilite_id).update(
            places_vendues=F("places_vendues") - verrou.nombre,
            mis_a_jour_le=maintenant,
        )
    return verrou


def liberer_verrous_expires(seance_id=None, maintenant=None):
    """
    Libère les places des paiements jamais terminés (verrous actifs dont le délai
    est dépassé). Renvoie le nombre de verrous libérés. Appelée automatiquement
    par `verrouiller` quand une séance semble pleine ; peut aussi être lancée
    régulièrement : `python manage.py liberer_verrous_expires`.
    """
    maintenant = maintenant or timezone.now()
    verrous = Verrou.objects.filter(statut=Verrou.Statut.ACTIF, expire_le__lte=maintenant)
    if seance_id is not None:
        verrous = verrous.filter(disponibilite__seance_id=seance_id)

    liberes = 0
    for reference in list(verrous.values_list("reference", flat=True)):
        try:
            _terminer_verrou_actif(reference, Verrou.Statut.EXPIRE)
            liberes += 1
        except VerrouInvalide:
            continue  # confirmé ou libéré par une autre caisse entre-temps
    return liberes
