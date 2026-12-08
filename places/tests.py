"""
Tests du module « Places et disponibilités ».

    python manage.py test places

Le test de concurrence (threads) ne s'exécute que sur PostgreSQL : sous SQLite,
la base de test est en mémoire et ne se partage pas entre threads. Le motif
UPDATE conditionnel utilisé dans services.py est le même sur les deux bases.
"""
import threading
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from .exceptions import (
    CapaciteInvalide,
    DisponibiliteIntrouvable,
    NombreInvalide,
    PlacesInsuffisantes,
    VerrouInvalide,
)
from .models import Disponibilite, Verrou
from .services import (
    ajuster_capacite,
    annuler_vente,
    confirmer_vente,
    creer_disponibilite,
    etat_des_places,
    liberer_verrou,
    liberer_verrous_expires,
    verrouiller,
)

SEANCE = 42


class CapaciteTests(TestCase):
    def test_creation_initialise_les_compteurs(self):
        d = creer_disponibilite(SEANCE, 150)
        self.assertEqual((d.capacite, d.places_vendues, d.places_verrouillees), (150, 0, 0))
        self.assertEqual(d.places_restantes, 150)

    def test_creation_est_idempotente(self):
        creer_disponibilite(SEANCE, 150)
        verrouiller(SEANCE, 3)
        d = creer_disponibilite(SEANCE, 90)  # n'écrase rien
        self.assertEqual(d.capacite, 150)
        self.assertEqual(d.places_restantes, 147)

    def test_capacite_invalide(self):
        for valeur in (-1, 1.5, True, "150"):
            with self.subTest(valeur=valeur), self.assertRaises(CapaciteInvalide):
                creer_disponibilite(SEANCE, valeur)

    def test_ajuster_capacite(self):
        creer_disponibilite(SEANCE, 150)
        self.assertEqual(ajuster_capacite(SEANCE, 90).capacite, 90)

    def test_ajuster_capacite_sous_les_places_prises_est_refuse(self):
        creer_disponibilite(SEANCE, 10)
        confirmer_vente(verrouiller(SEANCE, 6).reference)
        verrouiller(SEANCE, 2)  # 6 vendues + 2 retenues = 8
        with self.assertRaises(CapaciteInvalide):
            ajuster_capacite(SEANCE, 7)
        self.assertEqual(ajuster_capacite(SEANCE, 8).capacite, 8)

    def test_ajuster_capacite_seance_inconnue(self):
        with self.assertRaises(DisponibiliteIntrouvable):
            ajuster_capacite(999, 100)

    def test_etat_seance_inconnue(self):
        with self.assertRaises(DisponibiliteIntrouvable):
            etat_des_places(999)


class VerrouillageTests(TestCase):
    def setUp(self):
        creer_disponibilite(SEANCE, 150)

    def test_verrouiller_decremente_les_places_restantes(self):
        verrou = verrouiller(SEANCE, 4)
        d = etat_des_places(SEANCE)
        self.assertEqual(verrou.statut, Verrou.Statut.ACTIF)
        self.assertEqual((d.places_vendues, d.places_verrouillees, d.places_restantes), (0, 4, 146))

    def test_trop_de_places_demandees(self):
        verrouiller(SEANCE, 148)
        with self.assertRaises(PlacesInsuffisantes) as ctx:
            verrouiller(SEANCE, 3)
        self.assertEqual(ctx.exception.restantes, 2)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 2)  # rien n'a bougé

    def test_demander_exactement_les_places_restantes_est_autorise(self):
        verrouiller(SEANCE, 149)
        verrouiller(SEANCE, 1)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 0)

    def test_derniere_place_pas_vendue_deux_fois(self):
        ajuster_capacite(SEANCE, 1)
        verrouiller(SEANCE, 1)
        with self.assertRaises(PlacesInsuffisantes):
            verrouiller(SEANCE, 1)

    def test_nombre_invalide(self):
        for valeur in (0, -2, 1.5, True, None, "2"):
            with self.subTest(valeur=valeur), self.assertRaises(NombreInvalide):
                verrouiller(SEANCE, valeur)

    def test_seance_sans_disponibilite(self):
        with self.assertRaises(DisponibiliteIntrouvable):
            verrouiller(999, 1)


class ConfirmationTests(TestCase):
    def setUp(self):
        creer_disponibilite(SEANCE, 150)

    def test_confirmer_transforme_les_places_retenues_en_vendues(self):
        verrou = verrouiller(SEANCE, 4)
        confirmer_vente(verrou.reference)
        d = etat_des_places(SEANCE)
        self.assertEqual((d.places_vendues, d.places_verrouillees, d.places_restantes), (4, 0, 146))

    def test_confirmer_deux_fois_est_refuse(self):
        verrou = verrouiller(SEANCE, 2)
        confirmer_vente(verrou.reference)
        with self.assertRaises(VerrouInvalide):
            confirmer_vente(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 2)

    def test_confirmer_verrou_inconnu(self):
        import uuid

        with self.assertRaises(VerrouInvalide):
            confirmer_vente(uuid.uuid4())

    def test_liberer_rend_les_places(self):
        verrou = verrouiller(SEANCE, 5)
        liberer_verrou(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 150)

    def test_on_ne_peut_pas_confirmer_apres_liberation(self):
        verrou = verrouiller(SEANCE, 5)
        liberer_verrou(verrou.reference)
        with self.assertRaises(VerrouInvalide):
            confirmer_vente(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 0)

    def test_on_ne_peut_pas_liberer_une_vente_confirmee(self):
        verrou = verrouiller(SEANCE, 5)
        confirmer_vente(verrou.reference)
        with self.assertRaises(VerrouInvalide):
            liberer_verrou(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 5)


class AnnulationTests(TestCase):
    def setUp(self):
        creer_disponibilite(SEANCE, 150)

    def test_annuler_une_vente_rend_ses_places(self):
        verrou = verrouiller(SEANCE, 4)
        confirmer_vente(verrou.reference)
        annuler_vente(verrou.reference)
        d = etat_des_places(SEANCE)
        self.assertEqual((d.places_vendues, d.places_restantes), (0, 150))
        verrou.refresh_from_db()
        self.assertEqual(verrou.statut, Verrou.Statut.ANNULE)

    def test_double_annulation_refusee(self):
        verrou = verrouiller(SEANCE, 4)
        confirmer_vente(verrou.reference)
        annuler_vente(verrou.reference)
        with self.assertRaises(VerrouInvalide):
            annuler_vente(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 150)

    def test_annuler_une_vente_non_encaissee_est_refuse(self):
        verrou = verrouiller(SEANCE, 4)
        with self.assertRaises(VerrouInvalide):
            annuler_vente(verrou.reference)

    def test_annulation_ne_touche_pas_les_autres_ventes(self):
        v1 = verrouiller(SEANCE, 3)
        v2 = verrouiller(SEANCE, 2)
        confirmer_vente(v1.reference)
        confirmer_vente(v2.reference)
        annuler_vente(v1.reference)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 2)


class ExpirationTests(TestCase):
    def setUp(self):
        creer_disponibilite(SEANCE, 10)

    def test_liberer_verrous_expires(self):
        verrouiller(SEANCE, 4, duree=timedelta(seconds=-1))   # déjà expiré
        verrouiller(SEANCE, 3, duree=timedelta(minutes=5))    # encore valable
        self.assertEqual(liberer_verrous_expires(), 1)
        d = etat_des_places(SEANCE)
        self.assertEqual((d.places_verrouillees, d.places_restantes), (3, 7))

    def test_verrouiller_libere_automatiquement_les_expires(self):
        verrouiller(SEANCE, 10, duree=timedelta(seconds=-1))  # séance « pleine » mais abandonnée
        verrou = verrouiller(SEANCE, 6)                       # doit réussir
        self.assertEqual(verrou.nombre, 6)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 4)

    def test_verrou_non_expire_n_est_pas_libere_par_verrouiller(self):
        verrouiller(SEANCE, 10, duree=timedelta(minutes=5))
        with self.assertRaises(PlacesInsuffisantes):
            verrouiller(SEANCE, 1)

    def test_verrou_expire_non_nettoye_peut_encore_etre_confirme(self):
        verrou = verrouiller(SEANCE, 2, duree=timedelta(seconds=-1))
        confirmer_vente(verrou.reference)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 2)

    def test_verrou_expire_nettoye_ne_peut_plus_etre_confirme(self):
        verrou = verrouiller(SEANCE, 2, duree=timedelta(seconds=-1))
        liberer_verrous_expires()
        with self.assertRaises(VerrouInvalide):
            confirmer_vente(verrou.reference)


class StatutTests(TestCase):
    def test_statuts(self):
        d = creer_disponibilite(SEANCE, 90)
        self.assertEqual(d.statut, Disponibilite.Statut.OUVERTE)
        confirmer_vente(verrouiller(SEANCE, 84).reference)
        self.assertEqual(etat_des_places(SEANCE).statut, Disponibilite.Statut.PRESQUE_COMPLETE)
        confirmer_vente(verrouiller(SEANCE, 6).reference)
        d = etat_des_places(SEANCE)
        self.assertEqual(d.statut, Disponibilite.Statut.COMPLETE)
        self.assertEqual(d.taux_remplissage, 1.0)


class ContrainteEnBaseTests(TestCase):
    def test_la_base_refuse_la_surreservation(self):
        d = creer_disponibilite(SEANCE, 10)
        d.places_vendues = 8
        d.places_verrouillees = 5
        with self.assertRaises(IntegrityError), transaction.atomic():
            d.save()


@skipUnlessDBFeature("has_select_for_update")  # vrai pour PostgreSQL, faux pour SQLite
class ConcurrenceTests(TransactionTestCase):
    """30 caisses veulent chacune 1 place sur une séance de 10 places."""

    def _lancer(self, fonction, nombre_threads):
        resultats, verrou = [], threading.Lock()
        depart = threading.Barrier(nombre_threads)

        def travailleur():
            try:
                depart.wait()
                resultat = fonction()
            except Exception as erreur:  # noqa: BLE001 - on compte chaque type d'erreur
                resultat = type(erreur).__name__
            finally:
                connection.close()
            with verrou:
                resultats.append(resultat)

        threads = [threading.Thread(target=travailleur) for _ in range(nombre_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return resultats

    def test_pas_de_survente_en_parallele(self):
        creer_disponibilite(SEANCE, 10)
        resultats = self._lancer(lambda: verrouiller(SEANCE, 1).reference, 30)
        reussites = [r for r in resultats if not isinstance(r, str)]
        self.assertEqual(len(reussites), 10)
        self.assertEqual(resultats.count("PlacesInsuffisantes"), 20)
        d = etat_des_places(SEANCE)
        self.assertEqual((d.places_verrouillees, d.places_restantes), (10, 0))

    def test_une_seule_confirmation_et_une_seule_annulation(self):
        creer_disponibilite(SEANCE, 10)
        verrou = verrouiller(SEANCE, 3)
        resultats = self._lancer(lambda: confirmer_vente(verrou.reference).reference, 10)
        self.assertEqual(len([r for r in resultats if not isinstance(r, str)]), 1)
        self.assertEqual(etat_des_places(SEANCE).places_vendues, 3)

        resultats = self._lancer(lambda: annuler_vente(verrou.reference).reference, 10)
        self.assertEqual(len([r for r in resultats if not isinstance(r, str)]), 1)
        self.assertEqual(etat_des_places(SEANCE).places_restantes, 10)


@override_settings(DEBUG=True)  # le test runner force DEBUG=False ; la page de démo en a besoin
class PageDemoTests(TestCase):
    """Nécessite `path("places/", include("places.urls"))` dans config/urls.py."""

    def setUp(self):
        self.utilisateur = get_user_model().objects.create_user("testeur", password="mdp-de-test-123")
        self.client.force_login(self.utilisateur)

    def _initialiser(self):
        self.client.post(reverse("places:initialiser"))

    def test_la_page_exige_une_connexion(self):
        self.client.logout()
        reponse = self.client.get(reverse("places:demo"))
        self.assertEqual(reponse.status_code, 302)

    @override_settings(DEBUG=False)
    def test_la_page_n_existe_pas_hors_mode_developpement(self):
        self.assertEqual(self.client.get(reverse("places:demo")).status_code, 404)

    def test_les_actions_refusent_le_get(self):
        self.assertEqual(self.client.get(reverse("places:initialiser")).status_code, 405)

    def test_initialiser_puis_afficher(self):
        self._initialiser()
        self.assertEqual(Disponibilite.objects.count(), 4)
        reponse = self.client.get(reverse("places:demo"))
        self.assertContains(reponse, "Conclave")
        self.assertContains(reponse, "Bientôt complet")

    def test_initialiser_deux_fois_ne_duplique_rien(self):
        self._initialiser()
        self._initialiser()
        self.assertEqual(Disponibilite.objects.count(), 4)

    def test_encaisser_decremente(self):
        self._initialiser()
        self.client.post(reverse("places:encaisser", args=[9003]), {"nombre": "3"})
        d = Disponibilite.objects.get(seance_id=9003)
        self.assertEqual((d.places_vendues, d.places_verrouillees), (115, 0))

    def test_encaisser_trop_de_places_est_refuse_et_explique(self):
        self._initialiser()
        reponse = self.client.post(reverse("places:encaisser", args=[9002]), {"nombre": "999"}, follow=True)
        self.assertEqual(Disponibilite.objects.get(seance_id=9002).places_vendues, 84)
        self.assertContains(reponse, "il ne reste que 6 place(s)")

    def test_nombre_non_numerique(self):
        self._initialiser()
        self.client.post(reverse("places:encaisser", args=[9003]), {"nombre": "abc"})
        self.assertEqual(Disponibilite.objects.get(seance_id=9003).places_vendues, 112)

    def test_paiement_en_cours_puis_confirmation(self):
        self._initialiser()
        self.client.post(reverse("places:demarrer_paiement", args=[9004]), {"nombre": "4"})
        d = Disponibilite.objects.get(seance_id=9004)
        self.assertEqual((d.places_vendues, d.places_verrouillees), (23, 4))
        verrou = Verrou.objects.get()
        self.client.post(reverse("places:confirmer", args=[verrou.reference]))
        d.refresh_from_db()
        self.assertEqual((d.places_vendues, d.places_verrouillees), (27, 0))

    def test_paiement_abandonne_rend_les_places(self):
        self._initialiser()
        self.client.post(reverse("places:demarrer_paiement", args=[9004]), {"nombre": "4"})
        verrou = Verrou.objects.get()
        self.client.post(reverse("places:liberer", args=[verrou.reference]))
        self.assertEqual(Disponibilite.objects.get(seance_id=9004).places_restantes, 127)

    def test_annuler_une_vente_depuis_la_page(self):
        self._initialiser()
        self.client.post(reverse("places:encaisser", args=[9003]), {"nombre": "5"})
        verrou = Verrou.objects.get()
        self.client.post(reverse("places:annuler", args=[verrou.reference]))
        self.assertEqual(Disponibilite.objects.get(seance_id=9003).places_vendues, 112)

    def test_reinitialiser_ne_supprime_que_la_demo(self):
        self._initialiser()
        creer_disponibilite(1, 100)  # une « vraie » séance
        self.client.post(reverse("places:encaisser", args=[9003]), {"nombre": "1"})
        self.client.post(reverse("places:reinitialiser"))
        self.assertEqual(list(Disponibilite.objects.values_list("seance_id", flat=True)), [1])
        self.assertEqual(Verrou.objects.count(), 0)
