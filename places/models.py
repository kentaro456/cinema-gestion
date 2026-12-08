"""
Modèles de l'application « Places et disponibilités ».

Principe : pour chaque séance, on tient trois compteurs.

    capacite            places de la salle (150, 150, 90 dans la maquette)
    places_vendues      billets encaissés
    places_verrouillees places retenues pendant qu'un paiement est en cours (RG07)

    places_restantes = capacite - places_vendues - places_verrouillees

Il n'y a ni plan de salle ni siège numéroté (périmètre du jalon J2) et aucune
réservation à l'avance (décision D07) : une place n'est « retenue » que le
temps d'un paiement, via un Verrou.

La séance est référencée par son identifiant (`seance_id`) et non par une clé
étrangère, car le modèle Séance appartient à un autre module. Une fois ce
modèle disponible, `seance_id` pourra être remplacé par une ForeignKey (voir
README_places.md).
"""
import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

# À partir de ce pourcentage de places prises (vendues + retenues), la séance
# est « presque complète ». Seuil supposé : la maquette ne le précise pas
# (elle affiche « Presque complète » à 93 % et « Ouverte » jusqu'à 79 %).
# À valider avec l'équipe.
SEUIL_PRESQUE_COMPLETE_POURCENT = 90


class Disponibilite(models.Model):
    """Compteurs de places d'une séance."""

    class Statut(models.TextChoices):
        OUVERTE = "ouverte", "Disponible"
        PRESQUE_COMPLETE = "presque_complete", "Bientôt complet"
        COMPLETE = "complete", "Complet"

    seance_id = models.PositiveBigIntegerField(
        "séance",
        unique=True,
        help_text="Identifiant de la séance (module Séances).",
    )
    capacite = models.PositiveIntegerField("capacité")
    places_vendues = models.PositiveIntegerField("places vendues", default=0)
    places_verrouillees = models.PositiveIntegerField(
        "places verrouillées (paiement en cours)", default=0
    )
    mis_a_jour_le = models.DateTimeField("mis à jour le", default=timezone.now, editable=False)

    class Meta:
        verbose_name = "disponibilité"
        verbose_name_plural = "disponibilités"
        constraints = [
            # Filet de sécurité en base : même un bug applicatif ne peut pas
            # produire de surréservation.
            models.CheckConstraint(
                condition=Q(places_vendues__lte=F("capacite") - F("places_verrouillees")),
                name="places_pas_de_surreservation",
            ),
        ]

    def __str__(self):
        return f"Séance {self.seance_id} : {self.places_restantes} place(s) restante(s) sur {self.capacite}"

    @property
    def places_restantes(self):
        return self.capacite - self.places_vendues - self.places_verrouillees

    @property
    def taux_remplissage(self):
        """Part de billets vendus (0 à 1), comme dans le tableau de la maquette."""
        if self.capacite == 0:
            return 0.0
        return self.places_vendues / self.capacite

    @property
    def statut(self):
        if self.places_restantes <= 0:
            return self.Statut.COMPLETE
        # Calcul en entiers (pas de flottants) pour que le seuil soit exact.
        places_prises = self.places_vendues + self.places_verrouillees
        if places_prises * 100 >= self.capacite * SEUIL_PRESQUE_COMPLETE_POURCENT:
            return self.Statut.PRESQUE_COMPLETE
        return self.Statut.OUVERTE


class Verrou(models.Model):
    """
    Places retenues le temps d'un paiement.

    Cycle de vie :

        actif ──► confirme ──► annule     (vente encaissée, puis annulée)
          ├─────► libere                  (paiement abandonné ou refusé)
          └─────► expire                  (paiement jamais terminé)
    """

    class Statut(models.TextChoices):
        ACTIF = "actif", "Actif (paiement en cours)"
        CONFIRME = "confirme", "Confirmé (billets vendus)"
        LIBERE = "libere", "Libéré"
        EXPIRE = "expire", "Expiré"
        ANNULE = "annule", "Vente annulée"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    disponibilite = models.ForeignKey(
        Disponibilite, on_delete=models.PROTECT, related_name="verrous"
    )
    nombre = models.PositiveIntegerField("nombre de places", validators=[MinValueValidator(1)])
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIF)
    cree_le = models.DateTimeField(default=timezone.now)
    expire_le = models.DateTimeField()
    termine_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "verrou de places"
        verbose_name_plural = "verrous de places"
        constraints = [
            models.CheckConstraint(condition=Q(nombre__gte=1), name="verrou_nombre_positif"),
        ]
        indexes = [models.Index(fields=["statut", "expire_le"])]

    def __str__(self):
        return f"{self.nombre} place(s) · {self.get_statut_display()} · {self.reference}"
