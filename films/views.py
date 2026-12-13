from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import FilmForm
from .models import Film


class FilmListView(LoginRequiredMixin, ListView):
    """Liste des films, avec recherche par titre."""

    model = Film
    template_name = "films/film_list.html"
    context_object_name = "films"

    def get_queryset(self):
        queryset = super().get_queryset()
        recherche = self.request.GET.get("q", "").strip()
        if recherche:
            queryset = queryset.filter(titre__icontains=recherche)
        return queryset


class FilmDetailView(LoginRequiredMixin, DetailView):
    """Détail d'un film et de ses séances programmées."""

    model = Film
    template_name = "films/film_detail.html"
    context_object_name = "film"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["seances"] = self.object.seances.select_related("salle").order_by("debut")
        return context


class FilmCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    """Ajout d'un film."""

    permission_required = "films.add_film"
    model = Film
    form_class = FilmForm
    template_name = "films/film_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Le film « {self.object.titre} » a été ajouté.")
        return response


class FilmUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    """Modification d'un film."""

    permission_required = "films.change_film"
    model = Film
    form_class = FilmForm
    template_name = "films/film_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Le film « {self.object.titre} » a été modifié.")
        return response
