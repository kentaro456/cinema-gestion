from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from films.models import Film
from salles.models import Salle

from .models import Seance


def heure(jour_heure):
    """Date-heure locale (Europe/Paris) pour les tests."""
    return timezone.make_aware(datetime.strptime(jour_heure, "%Y-%m-%d %H:%M"))


@override_settings(SEANCE_INTERVALLE_MINUTES=15)
class SeanceMetierTests(TestCase):
    def setUp(self):
        self.film = Film.objects.create(titre="Long métrage", duree_minutes=120)
        self.court = Film.objects.create(titre="Court métrage", duree_minutes=30)
        self.salle_a = Salle.objects.create(nom="Salle A", capacite=100)
        self.salle_b = Salle.objects.create(nom="Salle B", capacite=50)
        # Séance de référence : 20:00 -> 22:00 en salle A
        self.reference = Seance(film=self.film, salle=self.salle_a, debut=heure("2026-12-20 20:00"))
        self.reference.save()

    def test_fin_calculee_selon_la_duree_du_film(self):
        self.assertEqual(self.reference.fin, heure("2026-12-20 22:00"))

    def test_refuse_un_chevauchement_dans_la_meme_salle(self):
        conflit = Seance(film=self.court, salle=self.salle_a, debut=heure("2026-12-20 21:00"))
        with self.assertRaises(ValidationError):
            conflit.full_clean()

    def test_refuse_un_creneau_qui_ne_respecte_pas_l_intervalle(self):
        # La séance de référence finit à 22:00 : démarrer à 22:10 ne laisse pas 15 min.
        trop_proche = Seance(film=self.court, salle=self.salle_a, debut=heure("2026-12-20 22:10"))
        with self.assertRaises(ValidationError):
            trop_proche.full_clean()

    def test_accepte_un_creneau_qui_respecte_l_intervalle(self):
        ok = Seance(film=self.court, salle=self.salle_a, debut=heure("2026-12-20 22:15"))
        ok.full_clean()  # ne lève pas d'exception

    def test_autorise_le_chevauchement_dans_une_autre_salle(self):
        autre_salle = Seance(film=self.film, salle=self.salle_b, debut=heure("2026-12-20 20:30"))
        autre_salle.full_clean()

    def test_une_seance_ne_se_compte_pas_elle_meme(self):
        self.reference.full_clean()  # ne doit pas se signaler comme conflit

    def test_intervalle_entre_deux_seances_avant_le_debut(self):
        avant = Seance(film=self.court, salle=self.salle_a, debut=heure("2026-12-20 18:00"))
        # Se termine à 18:30, la référence commence à 20:00 : pas de conflit.
        avant.full_clean()
        trop_tard = Seance(film=self.court, salle=self.salle_a, debut=heure("2026-12-20 19:50"))
        with self.assertRaises(ValidationError):
            trop_tard.full_clean()


@override_settings(SEANCE_INTERVALLE_MINUTES=15)
class SeanceVuesTests(TestCase):
    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user(username="programmateur", password="Mot-de-passe-test-42!")
        self.utilisateur.groups.add(Group.objects.get(name="Programmateur"))
        self.film = Film.objects.create(titre="Film programmé", duree_minutes=90)
        self.salle = Salle.objects.create(nom="Salle principale", capacite=120)
        Seance.objects.create(film=self.film, salle=self.salle, debut=heure("2026-12-21 18:00"))
        self.client.force_login(self.utilisateur)

    def test_liste_reservee_aux_utilisateurs_connectes(self):
        self.client.logout()
        response = self.client.get(reverse("seances:liste"))
        self.assertEqual(response.status_code, 302)

    def test_liste_affiche_les_seances(self):
        response = self.client.get(reverse("seances:liste"))
        self.assertContains(response, "Film programmé")
        self.assertContains(response, "Salle principale")

    def test_filtre_par_date(self):
        response = self.client.get(reverse("seances:liste"), {"date": "2026-12-22"})
        self.assertNotContains(response, "Film programmé")

    def test_programmation_valide_via_le_formulaire(self):
        response = self.client.post(reverse("seances:creer"), {
            "film": self.film.pk,
            "salle": self.salle.pk,
            "debut": "2026-12-21 21:00".replace(" ", "T"),
        })
        self.assertRedirects(response, reverse("seances:liste"))
        self.assertEqual(Seance.objects.count(), 2)

    def test_programmation_refusee_si_conflit(self):
        response = self.client.post(reverse("seances:creer"), {
            "film": self.film.pk,
            "salle": self.salle.pk,
            "debut": "2026-12-21T19:00",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Conflit d&#x27;horaire")
        self.assertEqual(Seance.objects.count(), 1)
