from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from core.roles import AGENT_BILLETTERIE, DROITS_PAR_ROLE, GESTIONNAIRE, PROGRAMMATEUR


class RolesTests(TestCase):
    def connecter(self, role):
        utilisateur = get_user_model().objects.create_user(username="compte_test", password="Mot-de-passe-test-42!")
        utilisateur.groups.add(Group.objects.get(name=role))
        self.client.force_login(utilisateur)

    def test_les_trois_roles_existent_avec_leurs_droits(self):
        for role, droits in DROITS_PAR_ROLE.items():
            groupe = Group.objects.get(name=role)
            obtenus = {f"{p.content_type.app_label}.{p.codename}" for p in groupe.permissions.all()}
            self.assertEqual(obtenus, set(droits), role)

    def test_programmateur_peut_ouvrir_les_formulaires(self):
        self.connecter(PROGRAMMATEUR)
        self.assertEqual(self.client.get(reverse("films:creer")).status_code, 200)
        self.assertEqual(self.client.get(reverse("seances:creer")).status_code, 200)

    def test_agent_de_billetterie_consulte_sans_modifier(self):
        self.connecter(AGENT_BILLETTERIE)
        self.assertEqual(self.client.get(reverse("films:liste")).status_code, 200)
        self.assertEqual(self.client.get(reverse("films:creer")).status_code, 403)
        self.assertEqual(self.client.get(reverse("seances:creer")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("films:liste")), reverse("films:creer"))

    def test_gestionnaire_ne_programme_pas_de_seance(self):
        self.connecter(GESTIONNAIRE)
        self.assertEqual(self.client.get(reverse("seances:liste")).status_code, 200)
        self.assertEqual(self.client.get(reverse("seances:creer")).status_code, 403)
