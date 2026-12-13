"""
Modèles de l'application « Salles ».

Modèle minimal : une salle a un nom et une capacité. Il suffit à la
programmation des séances (tâche 4.2). Le module salles complet pourra
l'enrichir sans casser les séances.
"""
from django.core.validators import MinValueValidator
from django.db import models


class Salle(models.Model):
    """Salle de projection du cinéma."""

    nom = models.CharField("nom de la salle", max_length=100, unique=True)
    capacite = models.PositiveIntegerField("capacité (nombre de places)", validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["nom"]
        verbose_name = "salle"
        verbose_name_plural = "salles"

    def __str__(self):
        return f"{self.nom} ({self.capacite} places)"
