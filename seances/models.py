"""
Modèles de l'application « Séances ».

Règles métier :
- l'heure de fin est calculée à partir de la durée du film ;
- deux séances ne peuvent pas se chevaucher dans une même salle, en tenant
  compte de l'intervalle paramétrable entre deux séances
  (réglage SEANCE_INTERVALLE_MINUTES dans config/settings.py).
"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from films.models import Film
from salles.models import Salle


def intervalle_minutes():
    """Intervalle minimal, en minutes, entre deux séances d'une même salle."""
    return getattr(settings, "SEANCE_INTERVALLE_MINUTES", 15)


def seances_en_conflit(salle, debut, fin, exclude_pk=None):
    """
    Renvoie les séances de la salle qui entrent en conflit avec la période
    [debut, fin], intervalle inclus.

    Deux séances A et B sont en conflit si :
        B.debut < A.fin + intervalle  ET  B.fin > A.debut - intervalle
    """
    intervalle = timedelta(minutes=intervalle_minutes())
    conflits = Seance.objects.filter(
        salle=salle,
        debut__lt=fin + intervalle,
        fin__gt=debut - intervalle,
    )
    if exclude_pk is not None:
        conflits = conflits.exclude(pk=exclude_pk)
    return conflits.select_related("film")


class Seance(models.Model):
    """Projection d'un film dans une salle à une heure donnée."""

    film = models.ForeignKey(
        Film,
        on_delete=models.PROTECT,  # on ne supprime pas un film encore programmé
        related_name="seances",
        verbose_name="film",
    )
    salle = models.ForeignKey(
        Salle,
        on_delete=models.PROTECT,
        related_name="seances",
        verbose_name="salle",
    )
    debut = models.DateTimeField("heure de début")
    fin = models.DateTimeField("heure de fin", editable=False)
    date_creation = models.DateTimeField("créée le", auto_now_add=True)

    class Meta:
        ordering = ["debut"]
        verbose_name = "séance"
        verbose_name_plural = "séances"

    def __str__(self):
        return f"{self.film} – {self.salle} – {timezone.localtime(self.debut):%d/%m/%Y %H:%M}"

    def calculer_fin(self):
        """Fixe l'heure de fin : début + durée du film."""
        if self.film_id and self.debut:
            self.fin = self.debut + timedelta(minutes=self.film.duree_minutes)

    def clean(self):
        super().clean()
        if not (self.film_id and self.salle_id and self.debut):
            return
        self.calculer_fin()
        conflits = seances_en_conflit(self.salle, self.debut, self.fin, exclude_pk=self.pk)
        if conflits.exists():
            autre = conflits.first()
            debut_local = timezone.localtime(autre.debut)
            fin_local = timezone.localtime(autre.fin)
            raise ValidationError(
                f"Conflit d'horaire : la salle « {self.salle.nom} » est déjà occupée par "
                f"« {autre.film.titre} » de {debut_local:%H:%M} à {fin_local:%H:%M} "
                f"(intervalle minimal de {intervalle_minutes()} min entre deux séances)."
            )

    def save(self, *args, **kwargs):
        self.calculer_fin()
        super().save(*args, **kwargs)
