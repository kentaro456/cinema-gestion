from django.core.management.base import BaseCommand

from places.services import liberer_verrous_expires


class Command(BaseCommand):
    help = "Libère les places des paiements jamais terminés (verrous expirés)."

    def handle(self, *args, **options):
        nombre = liberer_verrous_expires()
        self.stdout.write(self.style.SUCCESS(f"{nombre} verrou(x) expiré(s) libéré(s)."))
