"""
Rôles de l'application, sous forme de groupes Django.

Les noms viennent du cadrage du projet. Chaque module peut compléter les droits
d'un rôle avec sa propre migration (voir core/migrations/0001_roles.py).
"""

PROGRAMMATEUR = "Programmateur"
AGENT_BILLETTERIE = "Agent de billetterie"
GESTIONNAIRE = "Gestionnaire"

_CONSULTATION = ["films.view_film", "salles.view_salle", "seances.view_seance"]

DROITS_PAR_ROLE = {
    PROGRAMMATEUR: _CONSULTATION + [
        "films.add_film",
        "films.change_film",
        "seances.add_seance",
        "seances.change_seance",
    ],
    AGENT_BILLETTERIE: _CONSULTATION,
    GESTIONNAIRE: _CONSULTATION + [
        "salles.add_salle",
        "salles.change_salle",
    ],
}
