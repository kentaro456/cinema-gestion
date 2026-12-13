from datetime import date

from django.contrib import messages
from django.urls import reverse
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.views.generic import CreateView, ListView

from .forms import SeanceForm
from .models import Seance, intervalle_minutes


class SeanceListView(LoginRequiredMixin, ListView):
    """Séances programmées, filtrables par date (?date=AAAA-MM-JJ)."""

    model = Seance
    template_name = "seances/seance_list.html"
    context_object_name = "seances"

    def get_queryset(self):
        queryset = Seance.objects.select_related("film", "salle").order_by("debut")
        date_filtre = self.request.GET.get("date", "").strip()
        if date_filtre:
            try:
                jour = date.fromisoformat(date_filtre)
            except ValueError:
                pass
            else:
                queryset = queryset.filter(debut__date=jour)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["intervalle"] = intervalle_minutes()
        context["date_filtre"] = self.request.GET.get("date", "")
        return context


class SeanceCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    """Programmation d'une nouvelle séance."""

    permission_required = "seances.add_seance"
    model = Seance
    form_class = SeanceForm
    template_name = "seances/seance_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"La séance de « {self.object.film.titre} » a été programmée.")
        return response

    def get_success_url(self):
        return reverse("seances:liste")
