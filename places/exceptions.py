"""Erreurs métier du module « Places et disponibilités »."""


class PlacesError(Exception):
    """Classe de base : toutes les erreurs du module en héritent."""


class NombreInvalide(PlacesError, ValueError):
    """Le nombre de places demandé n'est pas un entier strictement positif."""


class CapaciteInvalide(PlacesError, ValueError):
    """Capacité négative, ou inférieure aux places déjà vendues / verrouillées."""


class DisponibiliteIntrouvable(PlacesError):
    """Aucune disponibilité n'a été créée pour cette séance."""


class PlacesInsuffisantes(PlacesError):
    """Pas assez de places restantes pour la demande (règle RG05)."""

    def __init__(self, demandees, restantes):
        self.demandees = demandees
        self.restantes = restantes
        super().__init__(
            f"{demandees} place(s) demandée(s), mais seulement {restantes} restante(s)."
        )


class VerrouInvalide(PlacesError):
    """Verrou introuvable, ou dans un état qui ne permet pas l'opération."""
