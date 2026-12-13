"""
Routes de l'application « Films » (préfixe /films/ dans config/urls.py).
"""
from django.urls import path

from . import views

app_name = "films"

urlpatterns = [
    path("", views.FilmListView.as_view(), name="liste"),
    path("nouveau/", views.FilmCreateView.as_view(), name="creer"),
    path("<int:pk>/", views.FilmDetailView.as_view(), name="detail"),
    path("<int:pk>/modifier/", views.FilmUpdateView.as_view(), name="modifier"),
]
