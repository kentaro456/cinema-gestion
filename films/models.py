"""
Modèles de l'application « Films ».
"""
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse


class Film(models.Model):
    """Film projetable dans le cinéma."""

    titre = models.CharField("titre", max_length=200)
    duree_minutes = models.PositiveIntegerField("durée (minutes)", validators=[MinValueValidator(1)])
    synopsis = models.TextField("synopsis", blank=True)
    date_creation = models.DateTimeField("ajouté le", auto_now_add=True)
    date_modification = models.DateTimeField("modifié le", auto_now=True)

    class Meta:
        ordering = ["titre"]
        verbose_name = "film"
        verbose_name_plural = "films"

    def __str__(self):
        return self.titre

    def get_absolute_url(self):
        return reverse("films:detail", args=[self.pk])
