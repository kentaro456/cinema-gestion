from django import forms

from .models import Seance


class SeanceForm(forms.ModelForm):
    """Programmation d'une séance : film, salle, date et heure de début."""

    debut = forms.DateTimeField(
        label="Date et heure de début",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    class Meta:
        model = Seance
        fields = ["film", "salle", "debut"]
        labels = {"film": "Film", "salle": "Salle"}
        widgets = {
            "film": forms.Select(attrs={"class": "form-select"}),
            "salle": forms.Select(attrs={"class": "form-select"}),
        }
