"""Administration des places : consultation seulement.

Les compteurs ne doivent changer que par les fonctions de `services.py`
(modifier un compteur à la main fausserait les places restantes).
"""
from django.contrib import admin

from .models import Disponibilite, Verrou


@admin.register(Disponibilite)
class DisponibiliteAdmin(admin.ModelAdmin):
    list_display = (
        "seance_id",
        "capacite",
        "places_vendues",
        "places_verrouillees",
        "places_restantes",
        "statut",
        "mis_a_jour_le",
    )
    readonly_fields = ("places_vendues", "places_verrouillees", "mis_a_jour_le")
    search_fields = ("seance_id",)

    @admin.display(description="Places restantes")
    def places_restantes(self, obj):
        return obj.places_restantes

    @admin.display(description="Statut")
    def statut(self, obj):
        return obj.statut.label


@admin.register(Verrou)
class VerrouAdmin(admin.ModelAdmin):
    list_display = ("reference", "disponibilite", "nombre", "statut", "cree_le", "expire_le")
    list_filter = ("statut",)
    readonly_fields = tuple(f.name for f in Verrou._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
