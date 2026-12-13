from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Film


class FilmModelTests(TestCase):
    def test_duree_doit_etre_positive(self):
        film = Film(titre="Titre", duree_minutes=0)
        with self.assertRaises(ValidationError):
            film.full_clean()

    def test_str_renvoie_le_titre(self):
        self.assertEqual(str(Film(titre="Amélie", duree_minutes=120)), "Amélie")


class FilmViewsTests(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user(username="gerant_films", password="Mot-de-passe-test-42!")
        self.utilisateur.groups.add(Group.objects.get(name="Programmateur"))
        self.film = Film.objects.create(titre="Le Voyage", duree_minutes=95, synopsis="Un voyage.")

    def test_liste_reservee_aux_utilisateurs_connectes(self):
        response = self.client.get(reverse("films:liste"))
        self.assertEqual(response.status_code, 302)

    def test_liste_affiche_les_films(self):
        self.client.force_login(self.utilisateur)
        response = self.client.get(reverse("films:liste"))
        self.assertContains(response, "Le Voyage")

    def test_recherche_par_titre(self):
        Film.objects.create(titre="Autre film", duree_minutes=80)
        self.client.force_login(self.utilisateur)
        response = self.client.get(reverse("films:liste"), {"q": "voyage"})
        self.assertContains(response, "Le Voyage")
        self.assertNotContains(response, "Autre film")

    def test_detail_affiche_le_film(self):
        self.client.force_login(self.utilisateur)
        response = self.client.get(reverse("films:detail", args=[self.film.pk]))
        self.assertContains(response, "95 minutes")
        self.assertTemplateUsed(response, "films/film_detail.html")

    def test_ajout_d_un_film(self):
        self.client.force_login(self.utilisateur)
        response = self.client.post(reverse("films:creer"), {"titre": "Nouveau", "duree_minutes": 100, "synopsis": ""})
        nouveau = Film.objects.get(titre="Nouveau")
        self.assertRedirects(response, reverse("films:detail", args=[nouveau.pk]))

    def test_ajout_refuse_si_duree_invalide(self):
        self.client.force_login(self.utilisateur)
        response = self.client.post(reverse("films:creer"), {"titre": "Mauvais", "duree_minutes": 0})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Film.objects.filter(titre="Mauvais").exists())

    def test_modification_d_un_film(self):
        self.client.force_login(self.utilisateur)
        self.client.post(reverse("films:modifier", args=[self.film.pk]), {"titre": "Le Voyage 2", "duree_minutes": 100, "synopsis": ""})
        self.film.refresh_from_db()
        self.assertEqual(self.film.titre, "Le Voyage 2")
        self.assertEqual(self.film.duree_minutes, 100)
