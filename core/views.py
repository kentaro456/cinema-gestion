from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def home(request):
    """
    Tableau de bord simple : accueil après connexion.

    Présente l'état de chaque module ; les modules disponibles ont un lien.
    """
    modules = [
        {"nom": "Films", "description": "Titres et durées des films", "statut": "Disponible", "url_name": "films:liste"},
        {"nom": "Salles", "description": "Salles et capacités", "statut": "Gestion via l'administration", "url_name": None},
        {"nom": "Séances", "description": "Programmation et conflits d'horaires", "statut": "Disponible", "url_name": "seances:liste"},
        {"nom": "Billetterie", "description": "Ventes, règlements et billets", "statut": "En attente", "url_name": None},
    ]
    context = {
        "modules": modules,
        "titre_page": "Tableau de bord",
    }
    return render(request, "core/home.html", context)
