"""
Routes de l'application « Séances » (préfixe /seances/ dans config/urls.py).
"""
from django.urls import path

from . import views

app_name = "seances"

urlpatterns = [
    path("", views.SeanceListView.as_view(), name="liste"),
    path("nouvelle/", views.SeanceCreateView.as_view(), name="creer"),
]
