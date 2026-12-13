from django.contrib import admin

from .models import Seance


@admin.register(Seance)
class SeanceAdmin(admin.ModelAdmin):
    list_display = ("film", "salle", "debut", "fin")
    list_filter = ("salle",)
    readonly_fields = ("fin",)
