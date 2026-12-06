# Module « Places et disponibilités » (`places`)

Gère, pour chaque séance : la **capacité**, le **décrément** des places à la
vente, l'**annulation** d'une vente et l'**accès concurrent** (plusieurs caisses
sur la même séance).

Hors périmètre (jalon J2) : plan de salle, sièges numérotés, réservation en ligne.
Règles de la maquette prises en compte : **RG05** (places demandées ≤ places
restantes), **RG07** (places verrouillées pendant le paiement, impression
seulement après encaissement), **D07** (aucune réservation à l'avance).

## 1. Intégration dans le projet

1. Copier le dossier `places/` à la racine du projet (à côté de `films/`, `salles/`…).
2. Dans `config/settings.py`, ajouter `"places"` à `INSTALLED_APPS`.
   Aucune route à ajouter pour l'instant (le module n'a pas encore de page).
3. Créer et appliquer la migration, puis lancer les tests :

```powershell
python manage.py makemigrations places
python manage.py migrate
python manage.py test places
```

Committer le fichier `places/migrations/0001_initial.py` généré.

## 2. Modèle de données

| Modèle | Rôle | Champs principaux |
|---|---|---|
| `Disponibilite` | compteurs d'une séance (1 ligne par séance) | `seance_id`, `capacite`, `places_vendues`, `places_verrouillees` |
| `Verrou` | places retenues le temps d'un paiement, puis trace de la vente | `reference` (UUID), `disponibilite`, `nombre`, `statut`, `expire_le` |

`places_restantes = capacite − places_vendues − places_verrouillees`. C'est
exactement le découpage de la maquette (écran 2) : *112 vendus + 4 en cours de
vente → 34 places restantes sur 150*.

Une contrainte en base (`places_pas_de_surreservation`) interdit
`vendues + verrouillées > capacité`, même si un bug applicatif se glissait ailleurs.

Cycle d'un verrou :

```
actif ──► confirme ──► annule        (vente encaissée, puis annulée)
  ├─────► libere                     (paiement abandonné ou refusé)
  └─────► expire                     (paiement jamais terminé, délai 5 min)
```

## 3. Comment les autres modules l'utilisent

Tout passe par `places.services`. **Ne jamais modifier les compteurs directement.**

| Quand | Appel | Qui |
|---|---|---|
| Création d'une séance | `creer_disponibilite(seance.id, salle.capacite)` | module Séances |
| Séance déplacée dans une autre salle | `ajuster_capacite(seance.id, nouvelle_capacite)` | module Séances |
| Clic sur « Encaisser » | `verrou = verrouiller(seance_id, nb_billets)` | Billetterie |
| Paiement accepté | `confirmer_vente(verrou.reference)` **puis** imprimer (RG07) | Billetterie |
| Paiement refusé / abandonné | `liberer_verrou(verrou.reference)` | Billetterie |
| Bouton « Annuler la vente » | `annuler_vente(verrou.reference)` | Billetterie |
| Affichage des disponibilités | `etat_des_places(seance_id)` (`places_restantes`, `taux_remplissage`, `statut`) | Écran 3 |

Billetterie doit **mémoriser `verrou.reference`** dans sa table de ventes : c'est
le lien entre une vente et ses places (et ce qui empêche d'annuler deux fois).

Erreurs à intercepter (toutes héritent de `PlacesError`) :
`PlacesInsuffisantes` (afficher « il ne reste que N places »),
`VerrouInvalide`, `DisponibiliteIntrouvable`, `NombreInvalide`, `CapaciteInvalide`.

Exemple (vue d'encaissement) :

```python
from places.exceptions import PlacesInsuffisantes
from places.services import verrouiller, confirmer_vente, liberer_verrou

try:
    verrou = verrouiller(seance.id, nb_billets)
except PlacesInsuffisantes as e:
    messages.error(request, f"Il ne reste que {e.restantes} place(s).")
else:
    try:
        encaisser(...)                     # paiement
        confirmer_vente(verrou.reference)  # puis impression des billets
    except Exception:
        liberer_verrou(verrou.reference)
        raise
```

## 4. Accès concurrent : comment ça marche

Un schéma « lire le compteur, tester en Python, écrire » est dangereux : deux
caisses lisent « 1 place restante » et vendent toutes les deux. Ici chaque
changement est **un seul `UPDATE` conditionnel** exécuté atomiquement par la base :

```sql
UPDATE disponibilite
   SET places_verrouillees = places_verrouillees + n
 WHERE seance_id = … AND capacite >= places_vendues + places_verrouillees + n
```

0 ligne modifiée = plus assez de places, la vente est refusée. Les changements
d'état d'un verrou (`UPDATE … WHERE statut = 'actif'`) empêchent de confirmer ou
d'annuler deux fois. Ce motif ne dépend pas de `select_for_update()` (sans effet
sous SQLite) et fonctionne sur SQLite comme sur PostgreSQL.

**Réserve SQLite :** SQLite sérialise toutes les écritures. C'est correct, mais
avec plusieurs caisses simultanées on peut voir « database is locked ». Pour la
démonstration finale avec plusieurs postes, utiliser PostgreSQL (voir le README du projet).

## 5. Paiements abandonnés

Un verrou actif retient ses places 5 minutes (`DUREE_VERROU_PAR_DEFAUT`). Passé ce
délai, il est libéré :

- automatiquement, quand une vente échoue faute de places (`verrouiller` nettoie puis réessaie) ;
- ou par la commande `python manage.py liberer_verrous_expires` (à planifier toutes les minutes si besoin).

Un verrou expiré **mais pas encore nettoyé** peut encore être confirmé : le client
a peut-être déjà payé, il vaut mieux lui donner son billet que le refuser.

## 6. Hypothèses à valider avec l'équipe

- **Séance** référencée par `seance_id` (entier), car le modèle `Seance` n'existe pas encore.
  Quand il sera créé, remplacer par `models.OneToOneField("seances.Seance", …)` et refaire une migration.
- **Seuil « Bientôt complet »** fixé à 90 % de places prises (`SEUIL_PRESQUE_COMPLETE_POURCENT`) : la maquette ne le donne pas.
- **Annulation = vente entière.** Annuler un seul billet d'une vente n'est pas géré (la maquette n'a que « Annuler la vente »).
- Les statuts « Terminée » et « En cours » de l'écran 3 dépendent de l'heure de la séance : ils relèvent du module Séances, pas de celui-ci.
- Vendre pour une séance déjà commencée n'est pas contrôlé ici (c'est une règle de la billetterie).
- Le module n'a pas encore de vue : l'écran 3 (« Séances et disponibilités ») viendra quand `Seance` et `Film` existeront.
