# Questions ouvertes (à valider par la direction d'IBA)

En attendant une réponse, le site applique la **valeur par défaut** indiquée.
Chaque valeur est modifiable sans réécrire le site, sauf mention contraire.

## Réservations et paiement

| Question | Valeur par défaut actuelle |
|---|---|
| Jusqu'à quand vend-on un vol ? Le blocage des places affiché au client dit « 24 h, ou jusqu'à 2 h avant le départ », mais la vente reste ouverte jusqu'à 1 h avant : une réservation faite entre 2 h et 1 h avant le départ est expirée dès sa création. | **Non tranché** — à corriger dès la décision (arrêter la vente 2 h avant est recommandé). |
| Quand un client déclare un paiement (preuve OM, virement…), le délai de 24 h est-il suspendu jusqu'à la vérification par IBA ? | Oui (phase 2). |
| « Intégrer l'API » : vols saisis par IBA (comme aujourd'hui) ou connexion en direct à une compagnie / un système de réservation (Amadeus…) ? | Vols saisis par IBA. Une connexion en direct serait un projet séparé (contrats, certification). |
| Qui peut confirmer ou refuser un paiement, et encaisser à l'agence ? | Rôles *Comptabilité* et *Administrateur*. Les *Agents* voient les paiements mais ne décident pas. |
| Les espèces peuvent-elles être « déclarées » en ligne ? | Non : elles bloqueraient des places sans limite. Le client paie à l'agence et le personnel l'enregistre dans la console. |
| Après un paiement refusé, combien de temps le client garde-t-il ses places ? | 2 h de plus (jamais au-delà de l'heure limite de vente). |
| Paiement partiel d'une réservation ? | Non : le montant total, en une fois. |
| Après paiement, qui émet le billet, et comment le client le reçoit-il ? | Un agent IBA émet le billet et le dépose dans la réservation (phase 2). |

## Paiement en ligne (prestataires)

| Question | Valeur par défaut actuelle |
|---|---|
| Prestataires prévus | CinetPay, Campay, API Orange Money / MTN, d'autres ensuite. La structure est prête (voir `docs/PAYMENT_PROVIDERS.md`) ; aucun n'est branché tant qu'IBA n'a pas de compte marchand. |
| Délai avant d'abandonner une tentative en ligne restée sans réponse | 15 minutes si le client veut repayer ; 2 heures pour la tâche quotidienne. Un paiement arrivé après abandon passe « à examiner ». |
| Remboursements en ligne | Non automatisés : les cas « à examiner » sont traités par la comptabilité (remboursement chez le prestataire), puis marqués « traité » avec une note. |

## Comptes entreprise, crédit et factures

| Question | Valeur par défaut actuelle |
|---|---|
| Que se passe-t-il quand une entreprise dépasse son plafond de crédit ? | La réservation à crédit est refusée : le membre peut payer tout de suite, ou IBA augmente le plafond. |
| Qui, dans l'entreprise, peut réserver à crédit ? Qui voit et paie les factures ? | Tous les membres actifs réservent à crédit ; seuls les *Responsables* voient et paient les factures. |
| Une réservation est facturée sur quelle période ? | Celle où elle a été **faite** (pas celle du vol). Facture émise le lendemain de la fin de période. |
| Paiement d'une facture en plusieurs fois ? | Oui, chaque versement au plus égal au reste dû. |
| Relances ? | 3 jours avant l'échéance, puis chaque semaine en cas de retard, à l'adresse de facturation et aux responsables. |
| Facture en PDF joint à l'e-mail ? | Pas encore : l'e-mail contient le lien vers la facture, imprimable / enregistrable en PDF. |
| Annuler une réservation déjà facturée, ou corriger une facture (avoir) ? | Non prévu : la réservation facturée ne peut plus être annulée en ligne ; la comptabilité traite le cas. À définir. |
| Délai de paiement des factures ? | 15 jours (réglable par entreprise). |
| Facturation tous les 15 jours ou tous les mois ? | Mensuelle (réglable par entreprise). |
| TVA ou frais de service sur les factures ? Format du numéro de facture ? | Aucun : le montant est le prix du billet. Numéro `FA-2026-00001`. |
| Un responsable d'entreprise voit les réservations de tous les membres ; un simple membre voit seulement les siennes. Est-ce la bonne règle ? | Oui (déjà en place). |

## Visas et carnet de voyage

| Question | Valeur par défaut actuelle |
|---|---|
| Frais de service IBA par visa ? | Fixés pays par pays par le personnel. Le visa n'est proposé en ligne que si ces frais sont renseignés. |
| Texte de la mention « le paiement ne garantit pas le visa » | En place (FR/EN), version « visa-2026-12-v1 », acceptée avant paiement et conservée avec la date. **À valider par la direction.** |
| Frais consulaires / du pays (en plus des frais IBA) | Non gérés : seuls les frais de service IBA sont payés sur le site. À préciser (inclus, payés à part, payés par IBA puis refacturés ?). |
| Combien de temps garder les documents des demandes de visa ? | **Non défini** : conservés pour l'instant (contrairement aux scans du carnet, supprimés 30 jours après le voyage). À décider avec l'avis juridique. |
| Visa à l'arrivée et pays sans visa | Pas de demande en ligne (rien à déposer) : la page du pays explique simplement les conditions. |
| Passeports non camerounais ? | Passeport camerounais seulement, au début. |
| Validité minimale du passeport quand le pays ne précise rien ? | 6 mois après la date de retour. |
| Qui, chez IBA, vérifie régulièrement les conditions d'entrée de chaque pays ? | **Personne n'est désigné.** Un pays non vérifié n'est pas proposé aux clients. |
| Texte de consentement et durée de conservation des passeports et documents de visa (loi camerounaise sur les données personnelles) ? | **À valider (avis juridique recommandé).** En place : case de consentement obligatoire avant tout envoi de scan (texte versionné « 2026-12-v1 »), scans supprimés automatiquement 30 jours après le voyage ; les dates saisies sont conservées. |
| Un pays dont IBA n'a pas encore vérifié les conditions : que voit le client ? | Un point rouge « contactez IBA » : le carnet ne peut pas être complet. |
| Liste des pays à e-Visa et leurs exigences | **Non remplie** : à saisir et vérifier par le personnel d'IBA sur les sources officielles (aucune règle n'est inventée par le site). |
| Les dates du voyage sont calculées en heure du Cameroun. Un vol qui arrive après minuit à destination peut compter un jour d'écart. | Accepté pour l'instant ; à affiner avec les fuseaux horaires des aéroports si nécessaire. |
| Hébergement : Vercel limite chaque envoi à environ 4,5 Mo. Les scans de passeport doivent rester sous 4 Mo, ou être envoyés directement au stockage, ou le site doit passer sur un serveur (VPS). | Limite de 4 Mo par fichier. Décision à prendre avant la phase 5. |

## Comptes clients (phase 1, en place)

| Question | Valeur par défaut actuelle |
|---|---|
| Inscription libre des particuliers ? | Oui, avec confirmation de l'adresse e-mail. Les comptes entreprise sont créés par IBA. |
| Longueur minimale des mots de passe ? | 10 caractères. |
| Blocage après échecs de connexion ? | 5 échecs pour un même e-mail depuis une même adresse IP → 15 minutes. |
