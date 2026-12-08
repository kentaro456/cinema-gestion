from django.urls import path

from . import views

app_name = "places"

urlpatterns = [
    path("demo/", views.demo, name="demo"),
    path("demo/initialiser/", views.initialiser, name="initialiser"),
    path("demo/reinitialiser/", views.reinitialiser, name="reinitialiser"),
    path("demo/seance/<int:seance_id>/encaisser/", views.encaisser, name="encaisser"),
    path("demo/seance/<int:seance_id>/paiement/", views.demarrer_paiement, name="demarrer_paiement"),
    path("demo/verrou/<uuid:reference>/confirmer/", views.confirmer, name="confirmer"),
    path("demo/verrou/<uuid:reference>/liberer/", views.liberer, name="liberer"),
    path("demo/verrou/<uuid:reference>/annuler/", views.annuler, name="annuler"),
]
