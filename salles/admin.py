from django.contrib import admin

from .models import Salle


@admin.register(Salle)
class SalleAdmin(admin.ModelAdmin):
    list_display = ("nom", "capacite")
    search_fields = ("nom",)
