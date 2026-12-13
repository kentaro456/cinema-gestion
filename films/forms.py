from django import forms

from .models import Film


class FilmForm(forms.ModelForm):
    """Formulaire d'ajout et de modification d'un film."""

    class Meta:
        model = Film
        fields = ["titre", "duree_minutes", "synopsis"]
        labels = {
            "titre": "Titre du film",
            "duree_minutes": "Durée (en minutes)",
            "synopsis": "Synopsis (facultatif)",
        }
        widgets = {
            "titre": forms.TextInput(attrs={"class": "form-control"}),
            "duree_minutes": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "synopsis": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }

    def clean_titre(self):
        titre = self.cleaned_data["titre"].strip()
        if not titre:
            raise forms.ValidationError("Le titre ne peut pas être vide.")
        return titre
