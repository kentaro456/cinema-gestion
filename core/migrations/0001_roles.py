"""Crée les trois rôles (groupes) et leurs droits."""
from django.contrib.auth.management import create_permissions
from django.db import migrations

from core.roles import DROITS_PAR_ROLE


def creer_roles(apps, schema_editor):
    # Pendant une migration, les permissions des modèles ne sont pas encore
    # créées : on le fait ici avant de les attribuer.
    for label in ("films", "salles", "seances"):
        configuration = apps.get_app_config(label)
        configuration.models_module = True
        create_permissions(configuration, apps=apps, verbosity=0)
        configuration.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    for nom, droits in DROITS_PAR_ROLE.items():
        groupe, _ = Group.objects.get_or_create(name=nom)
        for droit in droits:
            app_label, codename = droit.split(".")
            groupe.permissions.add(
                Permission.objects.get(content_type__app_label=app_label, codename=codename)
            )


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("films", "0001_initial"),
        ("salles", "0001_initial"),
        ("seances", "0001_initial"),
    ]

    # Retour arrière sans effet : on ne supprime pas des groupes déjà attribués.
    operations = [migrations.RunPython(creer_roles, migrations.RunPython.noop)]
