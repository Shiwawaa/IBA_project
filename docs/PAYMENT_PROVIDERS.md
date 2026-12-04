# Ajouter un prestataire de paiement en ligne

Le site est prêt à accueillir plusieurs prestataires (CinetPay, Campay, API Orange Money, API MTN MoMo,
et d'autres ensuite). **Ajouter un prestataire = un fichier Python + quelques réglages.** Les pages
(réservation, facture, visa), la console, les reçus et les factures ne changent pas.

## Comment ça marche

```
Client ──choisit un moyen « en ligne »──▶ payments/online.start_online_payment()
        ◀──redirigé vers la page du prestataire (Payment PENDING + ProviderTransaction)
Prestataire ──notification signée──▶ /paiement/notification/<code>/ ──▶ handle_notification()
                                         └─ vérifie la signature, puis DEMANDE le statut au prestataire
                                            (fetch_status, serveur à serveur) et l'applique
Client ──revient du prestataire──▶ /paiement/retour/<référence>/   (ne confirme JAMAIS à lui seul)
Tâche quotidienne ──▶ reconcile_pending() : revérifie les tentatives silencieuses et rattrape
                      les paiements arrivés après abandon (« à examiner »)
```

Règles garanties pour **tous** les prestataires (code commun dans `payments/online.py`) :

- un paiement n'est confirmé que si le prestataire dit **SUCCESS** à une requête serveur à serveur ;
- le **montant** et la **devise** doivent correspondre exactement, sinon le paiement passe « à examiner » ;
- une transaction du prestataire ne peut payer qu'une seule tentative (contrainte en base) ;
- confirmer est **idempotent** : une notification rejouée ne change rien ;
- argent reçu pour une réservation expirée, ou après abandon de la tentative : **jamais perdu**, il
  apparaît dans la console (*Paiements → À examiner*), traité par la Comptabilité ;
- chaque démarrage, notification et vérification est journalisé (`ProviderEvent`, sans secrets).

## Étapes pour ajouter « cinetpay » (exemple)

1. **Créer `payments/providers/cinetpay.py`** :

   ```python
   from . import register
   from .base import (FAILED, PENDING, SUCCESS, InvalidNotification, Notification,
                      PaymentProvider, ProviderError, StartResult, StatusResult)

   @register
   class CinetPayProvider(PaymentProvider):
       code = "cinetpay"
       label = "CinetPay"

       def start(self, transaction, *, return_url, notify_url, customer_email="", description=""):
           # Appel API du prestataire avec self.config["api_key"], transaction.reference,
           # transaction.amount_xaf, return_url, notify_url.
           # Erreur réseau / refus -> raise ProviderError(...)
           return StartResult(checkout_url=url_de_paiement, external_id=id_du_prestataire)

       def parse_notification(self, request):
           # Vérifier la signature (HMAC, jeton…) avec self.config["secret"].
           # Mauvaise signature -> raise InvalidNotification(...)
           return Notification(reference=..., external_id=...)

       def fetch_status(self, transaction):
           # Requête serveur à serveur : statut réel, montant, devise.
           return StatusResult(status=SUCCESS | FAILED | PENDING, amount_xaf=..., currency="XAF",
                               external_id=..., raw_status=statut_du_prestataire)
   ```

   Traduire les statuts du prestataire en `SUCCESS`, `FAILED` ou `PENDING` uniquement.
   Si le prestataire exige une réponse particulière à sa notification, redéfinir `notification_response()`.

2. **L'inscrire** dans `_load()` de `payments/providers/__init__.py` :
   `from . import cinetpay, manual, test_provider`.

3. **Réglages** (jamais de clé dans le code) — dans `config/settings/prod.py` :

   ```python
   if os.environ.get("CINETPAY_API_KEY"):
       PAYMENT_PROVIDERS["cinetpay"] = {
           "api_key": os.environ["CINETPAY_API_KEY"],
           "site_id": os.environ["CINETPAY_SITE_ID"],
           "secret": os.environ["CINETPAY_SECRET_KEY"],
       }
   ```

   puis ajouter ces variables dans Vercel et dans `.env.example` (sans valeurs).

4. **URL de notification à donner au prestataire** : `https://<votre-domaine>/paiement/notification/cinetpay/`.

5. **Activer** dans l'administration : *Moyens de paiement* → par exemple « Orange Money » → champ
   **Prestataire** = `cinetpay`. Le même type de paiement peut ainsi passer d'un traitement manuel à un
   prestataire sans rien changer d'autre (et revenir en `manual` en cas de panne du prestataire).

6. **Tests** : copier `payments/test_online.py` en remplaçant les réponses du prestataire par des
   simulations (`unittest.mock`), et tester au minimum : signature invalide refusée, notification
   rejouée sans effet, montant différent « à examiner », échec, statut en attente.
   Tester ensuite en **mode bac à sable** du prestataire avant la production.

## En développement

Le prestataire **`test`** simule une page de paiement (`/paiement/test-prestataire/<référence>/`) avec
« Simuler un paiement réussi / un échec ». Pour l'essayer : administration → un moyen de paiement →
Prestataire = `test`, actif. Il n'existe **pas** en production (absent de `PAYMENT_PROVIDERS`).
