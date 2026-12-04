"""Build locale/en/LC_MESSAGES/django.{po,mo} without gettext tooling.

The English catalogue is maintained in TRANSLATIONS below.  Run:

    python scripts/build_translations.py

Add --report to list msgids that still have no English translation.
"""
from __future__ import annotations

import re
import struct
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "locale" / "en" / "LC_MESSAGES"
SOURCE_DIRS = [ROOT / "website", ROOT / "booking", ROOT / "console", ROOT / "core", ROOT / "accounts", ROOT / "billing",
               ROOT / "payments", ROOT / "travel", ROOT / "visas"]


VAR_RE = re.compile(r"{{\s*(\w+)\s*}}")


def blocktrans_text(text: str) -> str:
    """Reproduce how Django turns a blocktrans body into a gettext msgid."""
    text = text.replace("%", "%%")
    return VAR_RE.sub(lambda match: f"%({match.group(1)})s", text)


def norm(text: str) -> str:
    text = (text.replace("\u2019", "'").replace("\u2018", "'")
                .replace("\u2014", "-").replace("\u2013", "-")
                .replace("\u00ab", '"').replace("\u00bb", '"')
                .replace("\u2026", "...").replace("\u00a0", " "))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = VAR_RE.sub(lambda match: f"%({match.group(1)})s", text)
    return re.sub(r"\s+", " ", text).strip().lower()


# French (normalised) -> English.  Keep template variables and HTML as-is.
TRANSLATIONS = {
    # Navigation / shared
    "accueil": "Home",
    "services": "Services",
    "equipe": "Team",
    "contact": "Contact",
    "langue": "Language",
    "menu": "Menu",
    "navigation mobile": "Mobile navigation",
    "pages": "Pages",
    "legal": "Legal",
    "nous joindre": "Get in touch",
    "nous contacter": "Contact us",
    "formulaire de contact": "Contact form",
    "conditions d'utilisation": "Terms of use",
    "contrat d'utilisation": "User agreement",
    "politique de confidentialite": "Privacy policy",
    "garanties": "Guarantees",
    "avis voyageurs": "Traveller reviews",
    "application": "App",
    "un produit de amg. tous droits reserves.": "an AMG product. All rights reserved.",
    "iba - international business aviation. flights, hotels, tours and more: we organise your whole trip.": "IBA — International Business Aviation. Flights, hotels, tours and more: we organise your whole trip.",
    "la marketplace de voyage qui connecte l'afrique au monde - vols, hotels, circuits et plus, payables en mobile money ou en miles.": "The travel marketplace connecting Africa to the world — flights, hotels, tours and more, payable with Mobile Money or miles.",

    # Home hero / booking widget
    "le nec plus ultra pour votre satisfaction.": "The ultimate in satisfaction.",
    "rechercher un vol": "Search a flight",
    "reservation de vols": "Flight booking",
    "reserver un vol": "Book a flight",
    "fermer": "Close",
    "type de recherche": "Search type",
    "vols": "Flights",
    "gerer ma reservation": "Manage my booking",
    "aller simple": "One way",
    "aller-retour": "Round trip",
    "itineraire": "Route",
    "depart*": "From*",
    "depart": "From",
    "arrivee*": "To*",
    "arrivee": "To",
    "dates": "Dates",
    "date de depart*": "Departure date*",
    "date de retour*": "Return date*",
    "passagers": "Passengers",
    "nombre de passagers": "Number of passengers",
    "chercher": "Search",
    "votre demande est envoyee a l'agence sur whatsapp : un conseiller vous repond avec les disponibilites et les tarifs.": "Your request is sent to the agency on WhatsApp: an advisor will reply with availability and prices.",
    "numero de reservation": "Booking number",
    "ex.: wukgnm": "e.g. WUKGNM",
    "code alphanumerique de 5 a 50 caracteres": "Alphanumeric code, 5 to 50 characters",
    "nom de famille": "Last name",
    "ex.: pierre martin": "e.g. John Smith",
    "nom tel qu'il apparait sur la reservation (ou code groupe)": "Name as it appears on the booking (or group code)",
    "continuer": "Continue",
    "votre demande est envoyee a l'agence sur whatsapp : un conseiller vous aide a modifier ou annuler votre reservation.": "Your request is sent to the agency on WhatsApp: an advisor will help you change or cancel your booking.",
    "decouvrir": "Discover",

    # Home stats / services
    "departs - iba": "Departures · IBA",
    "a l'heure": "On time",
    "voyageurs satisfaits": "Happy travellers",
    "pays desservis": "Countries served",
    "agences partenaires": "Partner agencies",
    "note moyenne voyageurs": "Average traveller rating",
    "nos services": "Our services",
    "votre carte d'embarquement pour tout le voyage": "Your boarding pass for the whole journey",
    "carte d'embarquement": "Boarding pass",
    "porte 01": "Gate 01",
    "porte 02": "Gate 02",
    "porte 03": "Gate 03",
    "porte 04": "Gate 04",
    "porte 05": "Gate 05",
    "porte 06": "Gate 06",
    "porte 07": "Gate 07",
    "porte 08": "Gate 08",
    "hotels": "Hotels",
    "circuits": "Tours",
    "croisieres": "Cruises",
    "location": "Car rental",
    "transferts": "Transfers",
    "assurance": "Insurance",
    "visa & pelerinage": "Visa & pilgrimage",
    "comparez et reservez au meilleur tarif sur les compagnies desservant l'afrique.": "Compare and book the best fares on airlines serving Africa.",
    "des adresses selectionnees, du budget au premium, partout sur le continent.": "Selected addresses, from budget to premium, across the continent.",
    "des itineraires cle en main avec guide bilingue et transferts inclus.": "Ready-made itineraries with a bilingual guide and transfers included.",
    "explorez les cotes africaines autrement, en toute serenite.": "Explore the African coast differently, with complete peace of mind.",
    "une voiture disponible des votre arrivee, avec ou sans chauffeur.": "A car ready when you arrive, with or without a driver.",
    "un chauffeur vous attend a l'aeroport, ou que vous atterrissiez.": "A driver waits for you at the airport, wherever you land.",
    "voyagez couvert, sans mauvaise surprise, ou que vous soyez.": "Travel covered, with no nasty surprises, wherever you are.",
    "un accompagnement pas a pas pour vos demarches, y compris hajj & omra.": "Step-by-step support with your paperwork, including Hajj & Umrah.",
    "reservation d'hotels": "Hotel booking",
    "circuits touristiques": "Sightseeing tours",
    "location de vehicules": "Car rental",
    "transferts aeroport": "Airport transfers",
    "assurance voyage": "Travel insurance",
    "assistance visa et pelerinage": "Visa and pilgrimage assistance",

    # Destinations / guarantees / payment / app / testimonials
    "destinations populaires": "Popular destinations",
    "iba vous emmene ou cette saison": "Where IBA takes you this season",
    "vue aerienne d'abidjan": "Aerial view of Abidjan",
    "direct - 2h50": "Direct · 2h50",
    "douala": "Douala",
    "vers": "to",
    "abidjan": "Abidjan",
    "architecture europeenne": "European architecture",
    "meilleur prix": "Best price",
    "yaounde": "Yaoundé",
    "paris": "Paris",
    "plage de kribi": "Kribi beach",
    "week-end": "Weekend",
    "circuit kribi & lobe": "Kribi & Lobé tour",
    "pourquoi iba": "Why IBA",
    "voyagez l'esprit tranquille": "Travel with peace of mind",
    "billet emis et garanti": "Ticket issued and guaranteed",
    "iba vous garantit chaque reservation.": "IBA guarantees every booking.",
    "annulation gratuite 24h": "Free cancellation within 24h",
    "changez d'avis sans frais dans les 24 heures suivant l'achat.": "Change your mind free of charge within 24 hours of purchase.",
    "paiement securise": "Secure payment",
    "mobile money mtn & orange, chiffre de bout en bout.": "MTN & Orange Mobile Money, encrypted end to end.",
    "assistance 7j/7": "24/7 assistance",
    "une equipe bilingue joignable a chaque etape du voyage.": "A bilingual team available at every stage of your trip.",
    "garantie iba": "IBA Guarantee",
    "sur chaque reservation, quel que soit le produit ou l'agence partenaire.": "On every booking, whatever the product or partner agency.",
    "paiement": "Payment",
    "payez comme vous voulez": "Pay however you like",
    "mobile money": "Mobile Money",
    "mtn momo & orange money, en quelques secondes depuis votre telephone.": "MTN MoMo & Orange Money, in seconds from your phone.",
    "miles de fidelite": "Loyalty miles",
    "smiles (air cote d'ivoire), star miles (camair-co) - ou un mix des deux.": "sMiles (Air Côte d'Ivoire), Star Miles (Camair-Co) — or a mix of both.",
    "application mobile": "Mobile app",
    "toute la puissance d'iba dans votre poche": "All the power of IBA in your pocket",
    "recherchez, reservez et suivez vos voyages ou que vous soyez. disponible bientot sur ios et android.": "Search, book and track your trips wherever you are. Coming soon on iOS and Android.",
    "bientot sur": "Coming soon on",
    "apercu de l'application iba": "IBA app preview",
    "ils voyagent avec iba": "They travel with IBA",
    "la confiance de milliers de voyageurs": "Trusted by thousands of travellers",
    "5 etoiles sur 5": "5 out of 5 stars",
    "reservation en 3 minutes depuis mon telephone, paiement en orange money, e-billet immediat. exactement ce qu'il me fallait.": "Booked in 3 minutes from my phone, paid with Orange Money, instant e-ticket. Exactly what I needed.",
    "le circuit kribi organise par l'agence partenaire etait impeccable, transferts inclus et guide tres pro.": "The Kribi tour organised by the partner agency was flawless, transfers included and a very professional guide.",
    "j'ai pu payer mon vol paris avec mes smiles cumules. simple, rapide, et l'assistance a repondu en quelques minutes.": "I paid for my Paris flight with my accumulated sMiles. Simple, fast, and support replied within minutes.",

    # Home footer tagline
    "la marketplace de voyage qui connecte l'afrique au monde.": "The travel marketplace connecting Africa to the world.",

    # Services page
    "nos services - iba": "Our services — IBA",
    "tous vos voyages, une seule agence": "All your travel, one agency",
    "decouvrez ce qu'iba peut organiser pour vous. cliquez sur un service pour nous ecrire directement a son sujet.": "Discover what IBA can organise for you. Click a service to write to us directly about it.",
    "nos services seront bientot presentes ici.": "Our services will be introduced here soon.",
    "(administrateur : lancez python manage.py seed_services ou ajoutez des services dans l'administration.)": "(Administrator: run python manage.py seed_services or add services in the admin.)",
    "demander ce service": "Request this service",
    "demander :": "Ask about:",
    "ecrire sur whatsapp": "Write on WhatsApp",
    "choisissez comment nous contacter a propos de ce service.": "Choose how to contact us about this service.",
    "le bouton whatsapp ouvre la conversation, mais le message ci-dessus n'est pas pre-rempli avec ce type de lien.": "The WhatsApp button opens the chat, but the message above is not pre-filled with this type of link.",
    "bonjour iba, je souhaite obtenir des informations sur le service": "Hello IBA, I would like information about the service",
    "pourriez-vous m'en dire plus ?": "Could you tell me more?",
    "merci,": "Thank you,",

    # Team page
    "notre equipe - iba": "Our team — IBA",
    "notre equipe": "Our team",
    "les personnes qui preparent votre voyage": "The people behind your trip",
    "une equipe a votre ecoute, avant, pendant et apres votre depart.": "A team that listens, before, during and after your trip.",
    "l'equipe sera bientot presentee ici.": "Our team will be introduced here soon.",
    "(administrateur : ajoutez les membres et leurs photos dans l'administration -> personnel.)": "(Administrator: add team members and photos in the admin → Staff.)",

    # Contact page
    "nous contacter - iba": "Contact us — IBA",
    "un projet de voyage ? parlons-en.": "A travel project? Let's talk.",
    "dites-nous ou vous voulez aller, nous nous occupons du reste.": "Tell us where you want to go, we'll handle the rest.",
    "ecrivez-nous sur whatsapp pour une reponse rapide, ou envoyez-nous un message par e-mail avec le formulaire ci-dessous.": "Message us on WhatsApp for a quick reply, or send an email using the form below.",
    "reponse rapide - ouvre whatsapp": "Quick reply — opens WhatsApp",
    "envoyer le message": "Send message",
    "merci ! votre message a bien ete transmis a iba. nous vous repondons tres vite.": "Thank you! Your message has been sent to IBA. We'll get back to you very soon.",
    "votre message a bien ete enregistre, mais l'envoi automatique a echoue. ecrivez-nous directement a <a href=\"mailto:{{ email }}\">{{ email }}</a>.": "Your message was saved, but automatic sending failed. Write to us directly at <a href=\"mailto:{{ email }}\">{{ email }}</a>.",
    "notre localisation": "Our location",
    "ou nous trouver": "Where to find us",
    "ouvrir dans google maps": "Open in Google Maps",
    "localisation d'iba sur google maps": "IBA location on Google Maps",
    "administrateur : renseignez iba_map_query (ou iba_map_embed_url) dans config/settings.py pour afficher la carte google maps.": "Administrator: set IBA_MAP_QUERY (or IBA_MAP_EMBED_URL) in config/settings.py to display the Google Maps map.",
    "administrateur : renseignez iba_whatsapp, iba_phone, iba_email et iba_address dans config/settings.py pour les afficher ici.": "Administrator: set IBA_WHATSAPP, IBA_PHONE, IBA_EMAIL and IBA_ADDRESS in config/settings.py to display them here.",
    "nom complet": "Full name",
    "nom complet*": "Full name*",
    "adresse e-mail": "Email address",
    "adresse e-mail*": "Email address*",
    "telephone (facultatif)": "Phone (optional)",
    "telephone": "Phone",
    "sujet": "Subject",
    "sujet*": "Subject*",
    "votre message": "Your message",
    "votre message*": "Your message*",
    "adresse": "Address",
    "horaires": "Opening hours",
    "ne pas remplir": "Do not fill",
    "autre demande": "Other request",
    "demande d'information": "Information request",

    # Booking pages
    "resultats": "Results",
    "retour a la recherche": "Back to search",
    "retour": "Return",
    "modifier": "Edit",
    "vol aller": "Outbound flight",
    "vol retour": "Return flight",
    "total estime": "Estimated total",
    "vol": "Flight",
    "par adulte": "per adult",
    "passager {{ n }} (adulte)": "Passenger {{ n }} (adult)",
    "vos informations": "Your details",
    "prenom": "First name",
    "nom": "Last name",
    "saisissez les noms exactement comme sur la piece d'identite ou le passeport.": "Enter names exactly as they appear on the ID card or passport.",
    "reserver et bloquer mes places": "Book and hold my seats",
    "recapitulatif": "Summary",
    "aller": "Outbound",
    "vos places sont bloquees 24 h (ou jusqu'a 2 h avant le depart). sans paiement dans ce delai, la reservation est annulee automatiquement.": "Your seats are held for 24 hours (or until 2 hours before departure). Without payment within that time, the booking is automatically cancelled.",
    "reservation": "Booking",
    "votre reservation est enregistree. conservez ce numero : il vous permettra de la retrouver.": "Your booking is confirmed. Keep this number: it will let you find it again.",
    "total": "Total",
    "a payer avant le": "To pay before",
    "passe ce delai, la reservation est annulee automatiquement et les places sont liberees.": "After this time, the booking is automatically cancelled and the seats are released.",
    "annuler cette reservation ?": "Cancel this booking?",
    "annuler la reservation": "Cancel booking",
    "paiement recu le": "Payment received on",
    "pour toute modification ou annulation, contactez l'agence a": "For any change or cancellation, contact the agency at",
    "en indiquant votre numero de reservation.": "quoting your booking number.",
    "en attente de paiement": "Awaiting payment",
    "confirmee": "Confirmed",
    "annulee": "Cancelled",
    "expiree": "Expired",
    "nouvelle recherche": "New search",

    # Booking plural forms
    "{{ counter }} passager": "{{ counter }} passenger",
    "{{ counter }} passagers": "{{ counter }} passengers",
    "{{ counter }} adulte": "{{ counter }} adult",
    "{{ counter }} adultes": "{{ counter }} adults",
    "plus que {{ counter }} place": "Only {{ counter }} seat left",
    "plus que {{ counter }} places": "Only {{ counter }} seats left",
    "aucun vol disponible ce jour-la pour {{ counter }} passager. choisissez un autre jour dans la barre ci-dessus.": "No flight available that day for {{ counter }} passenger. Choose another day in the bar above.",
    "aucun vol disponible ce jour-la pour {{ counter }} passagers. choisissez un autre jour dans la barre ci-dessus.": "No flight available that day for {{ counter }} passengers. Choose another day in the bar above.",
    "aucun vol retour disponible ce jour-la pour {{ counter }} passager.": "No return flight available that day for {{ counter }} passenger.",
    "aucun vol retour disponible ce jour-la pour {{ counter }} passagers.": "No return flight available that day for {{ counter }} passengers.",

    # Forms / e-mail
    "indiquez votre nom.": "Please enter your name.",
    "indiquez votre adresse e-mail.": "Please enter your email address.",
    "adresse e-mail invalide.": "Invalid email address.",
    "numero invalide (8 a 20 chiffres, \"+\" autorise).": "Invalid number (8 to 20 digits, \"+\" allowed).",
    "choisissez un sujet dans la liste.": "Choose a subject from the list.",
    "ecrivez votre message.": "Please write your message.",
    "votre message est trop court (10 caracteres minimum).": "Your message is too short (minimum 10 characters).",
    "nouveau message recu depuis le site iba": "New message received from the IBA website",
    "e-mail": "Email",
    "trop de messages envoyes depuis cet appareil. reessayez dans une heure.": "Too many messages sent from this device. Try again in an hour.",

    # Booking Python messages
    "le nombre de passagers doit etre compris entre 1 et 9.": "The number of passengers must be between 1 and 9.",
    "aeroport de depart ou d'arrivee invalide.": "Invalid departure or arrival airport.",
    "le depart et l'arrivee doivent etre differents.": "Departure and arrival must be different.",
    "date de depart invalide.": "Invalid departure date.",
    "date de retour invalide.": "Invalid return date.",
    "selection de vol invalide.": "Invalid flight selection.",
    "ce vol n'existe plus.": "This flight no longer exists.",
    "le vol %(number)s n'est plus disponible pour %(adults)s passager(s).": "Flight %(number)s is no longer available for %(adults)s passenger(s).",
    "le vol retour n'est pas compatible avec le vol aller.": "The return flight is not compatible with the outbound flight.",
    "passager %(n)s : renseignez un prenom et un nom valides, tels qu'ils figurent sur la piece d'identite.": "Passenger %(n)s: enter a valid first and last name, as shown on the ID document.",
    "numero de telephone invalide (8 a 20 chiffres, \"+\" autorise).": "Invalid phone number (8 to 20 digits, \"+\" allowed).",
    "trop de tentatives. reessayez dans quelques minutes.": "Too many attempts. Try again in a few minutes.",
    "aucune reservation ne correspond a ces informations.": "No booking matches this information.",
    "cette reservation ne peut plus etre annulee.": "This booking can no longer be cancelled.",
    "seule une reservation en attente peut etre marquee payee.": "Only a pending booking can be marked as paid.",
    "impossible de generer un numero de reservation. reessayez.": "Unable to generate a booking number. Please try again.",
    "le vol %(number)s n'est plus ouvert a la vente.": "Flight %(number)s is no longer on sale.",
    "le vol retour choisi n'est pas compatible avec le vol aller.": "The selected return flight is not compatible with the outbound flight.",
    "desole, il n'y a plus assez de places sur ce vol. relancez la recherche.": "Sorry, there are no longer enough seats on this flight. Please search again.",
    "numero invalide (8 a 20 chiffres, « + » autorise).": "Invalid number (8 to 20 digits, \"+\" allowed).",

    # JavaScript messages
    "le numero whatsapp de l'agence n'est pas encore configure. contactez-nous depuis la page contact.": "The agency's WhatsApp number is not configured yet. Contact us from the Contact page.",
    "whatsapp s'est ouvert avec votre demande : il ne reste qu'a appuyer sur envoyer.": "WhatsApp opened with your request: just press Send.",
    "whatsapp s'est ouvert : collez-y votre demande, elle a ete copiee.": "WhatsApp opened: paste your request, it has been copied.",
    "aucun aeroport trouve": "No airport found",
    "service indisponible, reessayez.": "Service unavailable, please try again.",
    "l'arrivee doit etre differente du depart": "Arrival must be different from departure",
    "selectionnez un aeroport dans la liste": "Select an airport from the list",
    "le champ depart est obligatoire": "The From field is required",
    "le champ arrivee est obligatoire": "The To field is required",
    "le champ date de depart est obligatoire": "The departure date field is required",
    "la date de depart est deja passee": "The departure date is in the past",
    "le champ retour est obligatoire": "The return field is required",
    "le retour doit etre apres le depart": "The return must be after departure",
    "le champ numero de reservation est obligatoire": "The booking number field is required",
    "numero invalide : lettres et chiffres uniquement, 5 a 50 caracteres": "Invalid number: letters and digits only, 5 to 50 characters",
    "le champ nom de famille est obligatoire": "The last name field is required",
    "bonjour iba, je souhaite reserver un vol.": "Hello IBA, I would like to book a flight.",
    "trajet": "Route",
    "type": "Type",
    "bonjour iba, je souhaite gerer ma reservation.": "Hello IBA, I would like to manage my booking.",
    "pouvez-vous m'indiquer les disponibilites et les tarifs ? merci.": "Could you tell me the availability and prices? Thank you.",
    "merci de me recontacter.": "Please contact me again.",

    # Remaining strings
    "(administrateur : ajoutez les membres et leurs photos dans l'administration \u2192 personnel.)": "(Administrator: add team members and photos in the admin \u2192 Staff.)",
    "direct \u00b7 2h50": "Direct \u00b7 2h50",
    "departs \u00b7 iba": "Departures \u00b7 IBA",
    "envoyez-nous un message": "Send us a message",
    "iba - le nec plus ultra pour votre satisfaction": "IBA \u2014 The ultimate in satisfaction",
    "iba - voyagez leger, reservez malin": "IBA \u2014 Travel light, book smart",
    "international business aviation": "International Business Aviation",
    "numero de telephone invalide (8 a 20 chiffres, \" + \" autorise).": "Invalid phone number (8 to 20 digits, \"+\" allowed).",
    "numero invalide (8 a 20 chiffres, \" + \" autorise).": "Invalid number (8 to 20 digits, \"+\" allowed).",
    "reponse rapide \u00b7 ouvre whatsapp": "Quick reply \u00b7 opens WhatsApp",
    "vols, hotels, circuits, croisieres, location, transferts, assurance et visa - reservez tout votre voyage en afrique en une seule application. payez en mobile money ou en miles.": "Flights, hotels, tours, cruises, car rental, transfers, insurance and visas \u2014 book your whole trip to Africa in a single app. Pay with Mobile Money or miles.",
    "\" j'ai pu payer mon vol paris avec mes smiles cumules. simple, rapide, et l'assistance a repondu en quelques minutes. \"": "\" I paid for my Paris flight with my accumulated sMiles. Simple, fast, and support replied within minutes. \"",
    "\" le circuit kribi organise par l'agence partenaire etait impeccable, transferts inclus et guide tres pro. \"": "\" The Kribi tour organised by the partner agency was flawless, transfers included and a very professional guide. \"",
    "\" reservation en 3 minutes depuis mon telephone, paiement en orange money, e-billet immediat. exactement ce qu'il me fallait. \"": "\" Booked in 3 minutes from my phone, paid with Orange Money, instant e-ticket. Exactly what I needed. \"",

    # Console (internal)
    "connexion": "Sign in",
    "console iba": "IBA Console",
    "accedez a la console iba.": "Access the IBA console.",
    "identifiant ou mot de passe incorrect.": "Incorrect username or password.",
    "nom d'utilisateur": "Username",
    "mot de passe": "Password",
    "se connecter": "Sign in",
    "retour au site": "Back to the site",
    "console": "Console",
    "bienvenue, {{ username }}. cette page est un point de depart pour votre tableau de bord.": "Welcome, {{ username }}. This page is a starting point for your dashboard.",
    "se deconnecter": "Sign out",
    # Security (core app)
    "connexion temporairement bloquee": "Sign-in temporarily blocked",
    "trop de tentatives de connexion ont echoue. pour proteger votre compte, la connexion est bloquee pendant 15 minutes.": "Too many sign-in attempts failed. To protect your account, sign-in is blocked for 15 minutes.",
    "si vous avez oublie votre mot de passe, contactez iba.": "If you have forgotten your password, please contact IBA.",
    "type de fichier non accepte. formats acceptes : %(types)s.": "File type not accepted. Accepted formats: %(types)s.",
    "fichier trop volumineux (maximum %(mb)s mo).": "File too large (maximum %(mb)s MB).",
    "le contenu du fichier ne correspond pas a son format.": "The file content does not match its format.",
    # Customer accounts (accounts app)
    "accedez a vos reservations et a votre espace client.": "Access your bookings and your customer area.",
    "au moins 10 caracteres, pas trop courant.": "At least 10 characters, not too common.",
    "bonjour %(name)s,": "Hello %(name)s,",
    "bonjour,": "Hello,",
    "ce lien de confirmation n'est plus valable (il expire au bout de 3 jours) ou il a ete mal copie.": "This confirmation link is no longer valid (it expires after 3 days) or it was copied incorrectly.",
    "ce lien n'est plus valable : il a deja servi ou il a expire (3 jours).": "This link is no longer valid: it has already been used or it has expired (3 days).",
    "choisir un mot de passe": "Choose a password",
    "choisissez votre mot de passe avec ce lien (valable 3 jours, utilisable une seule fois) :": "Choose your password with this link (valid for 3 days, single use):",
    "confirmez d'abord votre adresse e-mail grace au lien recu par e-mail.": "Please first confirm your email address using the link we emailed you.",
    "confirmez le mot de passe": "Confirm the password",
    "connecte avec %(email)s.": "Signed in as %(email)s.",
    "creer mon compte": "Create my account",
    "creer un compte": "Create an account",
    "demander un nouveau lien": "Request a new link",
    "enregistrer le mot de passe": "Save the password",
    "envoyer le lien": "Send the link",
    "iba vous a ouvert un acces a l'espace client : vous pourrez y reserver vos billets et suivre vos reservations.": "IBA has opened access to the customer area for you: you can book your tickets and follow your bookings there.",
    "iba vous a ouvert un acces a l'espace client pour %(company)s : vous pourrez y reserver vos billets et suivre vos factures.": "IBA has opened access to the customer area for %(company)s: you can book your tickets and follow your invoices there.",
    "iba - choisir un nouveau mot de passe": "IBA — Choose a new password",
    "iba - confirmez votre adresse e-mail": "IBA — Confirm your email address",
    "iba - votre acces a l'espace client": "IBA — Your access to the customer area",
    "iba - vous avez deja un compte": "IBA — You already have an account",
    "indiquez votre adresse e-mail : nous vous envoyons un lien pour choisir un nouveau mot de passe.": "Enter your email address: we will send you a link to choose a new password.",
    "j'ai deja un compte": "I already have an account",
    "l'equipe iba": "The IBA team",
    "les deux mots de passe ne sont pas identiques.": "The two passwords do not match.",
    "lien invalide ou expire": "Invalid or expired link",
    "merci d'avoir cree votre compte iba. pour l'activer, ouvrez ce lien (valable 3 jours) :": "Thank you for creating your IBA account. To activate it, open this link (valid for 3 days):",
    "mon compte": "My account",
    "mon espace": "My space",
    "mot de passe enregistre": "Password saved",
    "mot de passe oublie": "Forgotten password",
    "mot de passe oublie :": "Forgotten password:",
    "mot de passe oublie ?": "Forgotten password?",
    "pour vous connecter :": "To sign in:",
    "quelqu'un (peut-etre vous) a essaye de creer un compte iba avec cette adresse e-mail, qui en possede deja un.": "Someone (perhaps you) tried to create an IBA account with this email address, which already has one.",
    "recevoir un nouveau lien": "Get a new link",
    "retour a la connexion": "Back to sign in",
    "retrouvez toutes vos reservations au meme endroit. les comptes entreprise sont ouverts par iba : contactez-nous.": "Find all your bookings in one place. Company accounts are opened by IBA: contact us.",
    "rien recu apres quelques minutes ? regardez dans les courriers indesirables.": "Nothing after a few minutes? Check your spam folder.",
    "si l'adresse indiquee peut etre utilisee, un e-mail vient d'y etre envoye. cliquez sur le lien qu'il contient (valable 3 jours) pour continuer.": "If this address can be used, an email has just been sent to it. Click the link it contains (valid for 3 days) to continue.",
    "si un compte existe avec cette adresse, un lien pour choisir un nouveau mot de passe vient d'y etre envoye (valable 3 jours).": "If an account exists with this address, a link to choose a new password has just been sent to it (valid for 3 days).",
    "si vous n'etes pas a l'origine de cette demande, ignorez simplement ce message : votre mot de passe ne change pas.": "If you did not make this request, simply ignore this message: your password does not change.",
    "si vous n'etes pas a l'origine de cette demande, ignorez simplement ce message.": "If you did not make this request, simply ignore this message.",
    "trop de tentatives depuis votre connexion. reessayez dans une heure.": "Too many attempts from your connection. Please try again in an hour.",
    "votre adresse e-mail est confirmee. vous pouvez vous connecter.": "Your email address is confirmed. You can now sign in.",
    "votre identifiant de connexion est votre adresse e-mail : %(email)s": "Your sign-in name is your email address: %(email)s",
    "votre mot de passe est enregistre. vous pouvez maintenant vous connecter.": "Your password is saved. You can now sign in.",
    "vous avez demande a choisir un nouveau mot de passe pour votre compte iba. ouvrez ce lien (valable 3 jours, utilisable une seule fois) :": "You asked to choose a new password for your IBA account. Open this link (valid for 3 days, single use):",
    "verifiez votre boite e-mail": "Check your inbox",
    "ajouter une reservation": "Add a booking",
    "ajouter a mon compte": "Add to my account",
    "la reservation %(pnr)s est dans votre compte.": "Booking %(pnr)s is now in your account.",
    "nom d'un passager": "A passenger's last name",
    "retour a mon espace": "Back to my space",
    "vous avez reserve sans etre connecte ? ajoutez la reservation a votre compte avec son numero et le nom d'un passager.": "Booked without being signed in? Add the booking to your account with its number and a passenger's last name.",
    "adresse e-mail (identifiant) : %(email)s": "Email address (sign-in name): %(email)s",
    "aucune reservation pour le moment.": "No bookings yet.",
    "changer mon mot de passe": "Change my password",
    "compte entreprise : %(company)s.": "Company account: %(company)s.",
    "coordonnees, langue, mot de passe.": "Contact details, language, password.",
    "dernieres reservations": "Latest bookings",
    "enregistrer": "Save",
    "faite sans etre connecte.": "Made without being signed in.",
    "mes reservations": "My bookings",
    "mon profil": "My profile",
    "montant": "Amount",
    "page %(n)s sur %(total)s": "Page %(n)s of %(total)s",
    "precedentes": "Previous",
    "rechercher et reserver un billet.": "Search and book a ticket.",
    "retour a mon profil": "Back to my profile",
    "reserve par": "Booked by",
    "statut": "Status",
    "suivantes": "Next",
    "suivre ou annuler.": "Follow or cancel.",
    "voir toutes mes reservations": "See all my bookings",
    "votre mot de passe est modifie.": "Your password has been changed.",
    "votre profil est enregistre.": "Your profile is saved.",
    "vous voyez aussi les reservations des membres de %(company)s.": "You also see the bookings of the members of %(company)s.",
    "1. choisissez comment payer": "1. Choose how to pay",
    "2. une fois le paiement fait, dites-le-nous": "2. Once you have paid, let us know",
    "ce moyen de paiement n'est pas disponible.": "This payment method is not available.",
    "ce paiement a deja ete refuse.": "This payment has already been refused.",
    "ce paiement a deja ete traite.": "This payment has already been processed.",
    "cette reservation ne peut plus etre payee.": "This booking can no longer be paid.",
    "ex. : identifiant recu par sms, reference du virement": "E.g. ID received by SMS, transfer reference",
    "iba verifie chaque paiement avant de confirmer la reservation. votre reservation reste bloquee pendant la verification.": "IBA checks every payment before confirming the booking. Your booking stays held during the check.",
    "indiquez la reference de la transaction.": "Enter the transaction reference.",
    "indiquez le motif du refus : il sera communique au client.": "Enter the reason for refusing: it will be shown to the customer.",
    "indiquez toujours votre numero de reservation %(pnr)s dans le motif du paiement.": "Always quote your booking number %(pnr)s in the payment reference.",
    "j'ai paye : envoyer a iba": "I have paid: send to IBA",
    "joignez la preuve du paiement (capture, recu ou avis de virement).": "Attach the proof of payment (screenshot, receipt or transfer confirmation).",
    "la reservation n'est plus en attente de paiement (%(status)s) : contactez le client avant toute decision.": "The booking is no longer awaiting payment (%(status)s): contact the customer before deciding.",
    "le paiement en ligne n'est pas encore disponible. contactez iba pour payer votre reservation.": "Online payment is not available yet. Contact IBA to pay for your booking.",
    "merci ! iba verifie votre paiement et vous confirme la reservation par e-mail.": "Thank you! IBA is checking your payment and will confirm your booking by email.",
    "montant a payer": "Amount to pay",
    "moyen de paiement": "Payment method",
    "paiement declare le %(date)s (%(method)s) : iba le verifie. votre reservation reste bloquee pendant la verification.": "Payment declared on %(date)s (%(method)s): IBA is checking it. Your booking stays held during the check.",
    "payer la reservation": "Pay for the booking",
    "payer maintenant": "Pay now",
    "pour un paiement en especes a l'agence, la preuve n'est pas necessaire : l'agent confirme sur place.": "For a cash payment at the agency, no proof is needed: the agent confirms on the spot.",
    "preuve du paiement (pdf, jpg ou png, 4 mo maximum)": "Proof of payment (PDF, JPG or PNG, 4 MB maximum)",
    "retour a la reservation": "Back to the booking",
    "reference de la transaction": "Transaction reference",
    "un paiement est deja en cours de verification pour cette reservation.": "A payment for this booking is already being checked.",
    "un paiement est en cours de verification : il doit d'abord etre confirme ou refuse.": "A payment is being checked: it must first be confirmed or refused.",
    "votre dernier paiement n'a pas pu etre confirme :": "Your last payment could not be confirmed:",
    "votre paiement est en cours de verification par iba.": "Your payment is being checked by IBA.",
    "(sans compte, retrouvez-la avec votre numero de reservation et le nom d'un passager)": "(without an account, find it with your booking number and a passenger's last name)",
    "date": "Date",
    "iba a bien recu votre paiement : votre reservation %(pnr)s est confirmee.": "IBA has received your payment: your booking %(pnr)s is confirmed.",
    "iba n'a pas pu confirmer le paiement declare pour votre reservation %(pnr)s.": "IBA could not confirm the payment declared for your booking %(pnr)s.",
    "iba - paiement confirme, reservation %(pnr)s": "IBA — Payment confirmed, booking %(pnr)s",
    "iba - paiement non confirme, reservation %(pnr)s": "IBA — Payment not confirmed, booking %(pnr)s",
    "imprimer / enregistrer en pdf": "Print / save as PDF",
    "montant recu": "Amount received",
    "motif :": "Reason:",
    "n° de recu": "Receipt no.",
    "recu": "Receipt",
    "recu de paiement": "Payment receipt",
    "recu emis electroniquement par iba apres verification du paiement. il ne remplace pas le billet d'avion.": "Receipt issued electronically by IBA after checking the payment. It does not replace the plane ticket.",
    "voir mon recu": "See my receipt",
    "vos places restent bloquees jusqu'au %(date)s. vous pouvez payer a nouveau ici :": "Your seats stay held until %(date)s. You can pay again here:",
    "votre billet vous sera envoye par iba.": "IBA will send you your ticket.",
    "votre recu :": "Your receipt:",
    "votre reservation :": "Your booking:",
    "ref.": "ref.",
    "bon voyage !": "Have a good trip!",
    "iba prepare votre billet : vous le recevrez par e-mail et pourrez le telecharger ici.": "IBA is preparing your ticket: you will receive it by email and can download it here.",
    "iba - votre billet est pret, reservation %(pnr)s": "IBA — Your ticket is ready, booking %(pnr)s",
    "le billet ne peut etre emis que pour une reservation payee.": "A ticket can only be issued for a paid booking.",
    "telecharger mon billet": "Download my ticket",
    "votre billet electronique pour la reservation %(pnr)s est disponible. telechargez-le depuis votre reservation :": "Your e-ticket for booking %(pnr)s is available. Download it from your booking:",
    "cette reservation depasse le credit disponible de votre entreprise. payez-la maintenant ou contactez iba.": "This booking exceeds your company's available credit. Pay for it now or contact IBA.",
    "cette reservation est deja facturee : contactez la comptabilite.": "This booking has already been invoiced: contact accounting.",
    "credit disponible : %(amount)s.": "Available credit: %(amount)s.",
    "facturation a %(company)s impossible : credit disponible %(amount)s, insuffisant pour cette reservation.": "Cannot bill %(company)s: available credit %(amount)s is not enough for this booking.",
    "facturer a %(company)s (facture de fin de periode)": "Bill %(company)s (end-of-period invoice)",
    "le paiement a credit est reserve aux comptes entreprise.": "Payment on credit is for company accounts only.",
    "payer maintenant (orange money, momo, virement...)": "Pay now (Orange Money, MoMo, transfer…)",
    "reservation confirmee, facturee a %(company)s : elle figurera sur la facture de la periode.": "Booking confirmed, billed to %(company)s: it will appear on the invoice for the period.",
    "aucune facture pour le moment. les reservations facturees a votre entreprise sont regroupees sur une facture a la fin de chaque periode.": "No invoices yet. Bookings billed to your company are grouped on one invoice at the end of each period.",
    "client": "Customer",
    "consulter et payer la facture (virement, cheque, orange money, momo) depuis votre espace client :": "View and pay the invoice (transfer, cheque, Orange Money, MoMo) from your customer area:",
    "credit disponible (plafond %(limit)s)": "Available credit (limit %(limit)s)",
    "date d'emission": "Issue date",
    "en retard": "Overdue",
    "facture": "Invoice",
    "factures": "Invoices",
    "factures de l'entreprise, credit disponible.": "Company invoices, available credit.",
    "iba - facture %(number)s (%(company)s)": "IBA — Invoice %(number)s (%(company)s)",
    "iba - facture %(number)s en retard de paiement": "IBA — Invoice %(number)s is overdue",
    "iba - rappel : facture %(number)s a payer bientot": "IBA — Reminder: invoice %(number)s due soon",
    "la facture %(number)s arrive a echeance le %(date)s. reste a payer : %(amount)s.": "Invoice %(number)s is due on %(date)s. Amount outstanding: %(amount)s.",
    "la facture %(number)s etait a payer le %(date)s. reste a payer : %(amount)s.": "Invoice %(number)s was due on %(date)s. Amount outstanding: %(amount)s.",
    "mes factures": "My invoices",
    "montant du (factures non payees et reservations a facturer)": "Amount owed (unpaid invoices and bookings not yet invoiced)",
    "montants en francs cfa (xaf). merci d'indiquer le numero de facture dans le motif de votre paiement.": "Amounts in CFA francs (XAF). Please quote the invoice number in your payment reference.",
    "niu": "Tax ID (NIU)",
    "partiellement payee": "Partly paid",
    "paye le": "Paid on",
    "payee": "Paid",
    "pour toute question, contactez la comptabilite d'iba.": "For any question, contact IBA accounting.",
    "periode": "Period",
    "reste a payer": "Outstanding",
    "si le paiement est deja parti, merci de ne pas tenir compte de ce message.": "If the payment has already been sent, please ignore this message.",
    "toutes mes factures": "All my invoices",
    "voici la facture %(number)s des billets reserves du %(start)s au %(end)s.": "Here is invoice %(number)s for the tickets booked from %(start)s to %(end)s.",
    "a payer": "To pay",
    "echeance": "Due date",
    "cette facture est deja payee.": "This invoice has already been paid.",
    "iba a bien recu votre paiement de %(amount)s pour la facture %(number)s.": "IBA has received your payment of %(amount)s for invoice %(number)s.",
    "iba n'a pas pu confirmer le paiement de %(amount)s declare pour la facture %(number)s.": "IBA could not confirm the payment of %(amount)s declared for invoice %(number)s.",
    "iba - paiement non confirme, facture %(number)s": "IBA — Payment not confirmed, invoice %(number)s",
    "iba - paiement recu, facture %(number)s": "IBA — Payment received, invoice %(number)s",
    "indiquez toujours le numero de facture %(number)s dans le motif du paiement.": "Always quote invoice number %(number)s in the payment reference.",
    "indiquez un montant en francs cfa.": "Enter an amount in CFA francs.",
    "le montant depasse ce qui reste a payer sur la facture (%(amount)s xaf).": "The amount is more than what remains due on the invoice (%(amount)s XAF).",
    "merci ! iba verifie votre paiement et vous confirme sa reception par e-mail.": "Thank you! IBA is checking your payment and will confirm receipt by email.",
    "montant paye (xaf)": "Amount paid (XAF)",
    "payer": "Pay",
    "payer :": "Pay:",
    "payer cette facture": "Pay this invoice",
    "payer la facture": "Pay the invoice",
    "un paiement de cette facture est deja en cours de verification.": "A payment for this invoice is already being checked.",
    "voir la facture": "See the invoice",
    "vous pouvez declarer le paiement a nouveau ici :": "You can declare the payment again here:",
    "vous pouvez payer la facture en plusieurs fois.": "You can pay the invoice in several instalments.",
    "carnet de voyage": "Travel notebook",
    "carnet verifie a partir des informations que vous avez fournies. emportez vos documents originaux. depart le %(date)s.": "Notebook checked from the information you provided. Take your original documents. Departure on %(date)s.",
    "complet": "Complete",
    "correct :": "Correct:",
    "date d'expiration du passeport": "Passport expiry date",
    "documents demandes :": "Documents required:",
    "iba n'a pas encore verifie les conditions d'entree pour un passeport %(nationality)s dans ce pays : contactez-nous avant de voyager.": "IBA has not yet checked the entry requirements for a %(nationality)s passport in this country: contact us before travelling.",
    "iba verifie les conditions d'entree de chaque pays, mais elles peuvent changer : la decision finale appartient toujours aux autorites du pays de destination.": "IBA checks each country's entry requirements, but they can change: the final decision always rests with the authorities of the destination country.",
    "indiquez la date d'expiration de votre passeport.": "Enter your passport's expiry date.",
    "informations enregistrees pour %(name)s.": "Information saved for %(name)s.",
    "informations pratiques lues.": "Practical information read.",
    "j'accepte qu'iba conserve ces documents pour preparer mon voyage. ils sont supprimes automatiquement 30 jours apres mon retour.": "I agree that IBA keeps these documents to prepare my trip. They are deleted automatically 30 days after my return.",
    "j'ai lu ces informations": "I have read this information",
    "je suis vaccine(e) contre la fievre jaune": "I am vaccinated against yellow fever",
    "la fin du visa est avant son debut.": "The visa ends before it starts.",
    "le vaccin contre la fievre jaune est exige : confirmez-le (carnet de vaccination international).": "The yellow fever vaccine is required: confirm it (international vaccination certificate).",
    "les conditions d'entree de ce pays n'ont pas encore ete verifiees par iba : contactez-nous avant de voyager.": "IBA has not yet checked this country's entry requirements: contact us before travelling.",
    "lisez les informations pratiques (monnaie, sante, conseils), puis cliquez sur \" j'ai lu ces informations \".": "Read the practical information (currency, health, advice), then click \"I have read this information\".",
    "mon carnet de voyage": "My travel notebook",
    "monnaie": "Currency",
    "monnaie :": "Currency:",
    "nationalite du passeport": "Passport nationality",
    "pas de visa necessaire pour votre passeport.": "No visa needed for your passport.",
    "passeport valable jusqu'au %(expiry)s.": "Passport valid until %(expiry)s.",
    "pays de destination inconnu : contactez iba.": "Unknown destination country: contact IBA.",
    "pour envoyer un scan, cochez la case de consentement.": "To send a scan, tick the consent box.",
    "retour au carnet": "Back to the notebook",
    "scan du passeport (facultatif)": "Passport scan (optional)",
    "scan du visa (facultatif)": "Visa scan (optional)",
    "scans recus par iba. ils seront supprimes 30 jours apres votre retour.": "Scans received by IBA. They will be deleted 30 days after your return.",
    "site officiel :": "Official site:",
    "telecharger mon carnet de voyage": "Download my travel notebook",
    "un visa est obligatoire : indiquez ses dates de validite, ou demandez-le avec iba.": "A visa is required: enter its validity dates, or apply for it with IBA.",
    "vaccin contre la fievre jaune : confirme (emportez votre carnet jaune).": "Yellow fever vaccine: confirmed (take your yellow card).",
    "vaccin contre la fievre jaune exige.": "Yellow fever vaccine required.",
    "visa delivre a l'arrivee : prevoyez les documents et les frais demandes.": "Visa issued on arrival: bring the documents and fees required.",
    "visa valable du": "Visa valid from",
    "visa valable du %(start)s au %(end)s : il couvre votre sejour.": "Visa valid from %(start)s to %(end)s: it covers your stay.",
    "visa valable jusqu'au": "Visa valid until",
    "votre carnet n'est pas encore complet : corrigez les points en rouge.": "Your notebook is not complete yet: fix the items in red.",
    "votre passeport expire le %(expiry)s : il doit etre valable au moins %(months)s mois apres votre retour, soit jusqu'au %(needed)s. renouvelez-le avant de partir.": "Your passport expires on %(expiry)s: it must be valid at least %(months)s months after your return, i.e. until %(needed)s. Renew it before leaving.",
    "votre sejour dure %(days)s jours : le maximum autorise est de %(max)s jours.": "Your stay lasts %(days)s days: the maximum allowed is %(max)s days.",
    "votre visa commence le %(start)s mais vous arrivez le %(arrival)s : vous seriez refuse a l'embarquement.": "Your visa starts on %(start)s but you arrive on %(arrival)s: you would be refused boarding.",
    "votre visa expire le %(end)s mais vous repartez le %(leave)s.": "Your visa expires on %(end)s but you leave on %(leave)s.",
    "passeport, visa, vaccins : verifiez que tout est en regle avant de partir.": "passport, visa, vaccines: check everything is in order before you leave.",
    "a completer": "To complete",
    "a corriger :": "To fix:",
    "a lire :": "To read:",
    "acceptez d'abord les conditions (le paiement ne garantit pas l'obtention du visa).": "First accept the conditions (payment does not guarantee the visa).",
    "arrivee prevue": "Planned arrival",
    "aucun pays ne correspond. iba ajoute regulierement de nouveaux pays verifies : contactez-nous pour toute destination.": "No country matches. IBA regularly adds newly verified countries: contact us about any destination.",
    "aucune demande pour le moment.": "No applications yet.",
    "ce changement de statut n'est pas possible.": "This status change is not possible.",
    "cette demande de visa n'attend pas de paiement.": "This visa application is not awaiting payment.",
    "cette demande ne peut pas etre payee maintenant.": "This application cannot be paid now.",
    "cette demande ne peut plus etre modifiee.": "This application can no longer be changed.",
    "choisir un pays": "Choose a country",
    "cochez la case pour confirmer que vous avez compris ces conditions.": "Tick the box to confirm you have understood these conditions.",
    "conditions pour un passeport camerounais, verifiees par iba. pour les pays marques \" demande en ligne \", iba prepare et depose votre demande.": "Requirements for a Cameroonian passport, checked by IBA. For countries marked \"Apply online\", IBA prepares and files your application.",
    "demande de visa": "Visa application",
    "demande de visa : %(name)s": "Visa application: %(name)s",
    "demande en ligne": "Apply online",
    "document inconnu pour ce visa.": "Unknown document for this visa.",
    "document recu : %(label)s.": "Document received: %(label)s.",
    "documents": "Documents",
    "documents demandes": "Documents requested",
    "documents a fournir": "Documents to provide",
    "delai habituel : environ %(days)s jours.": "Usual processing time: about %(days)s days.",
    "depart prevu": "Planned departure",
    "deposee aupres du pays": "Filed with the country",
    "envoyer": "Send",
    "envoyez d'abord tous les documents obligatoires.": "First send all the mandatory documents.",
    "faire ma demande avec iba": "Apply with IBA",
    "faire une demande, suivre son traitement.": "Apply, follow the processing.",
    "fichier (pdf, jpg ou png, 4 mo maximum)": "File (PDF, JPG or PNG, 4 MB maximum)",
    "frais de service iba : %(fee)s": "IBA service fee: %(fee)s",
    "frais de service iba : %(fee)s. vous enverrez ensuite les documents demandes, puis vous paierez les frais.": "IBA service fee: %(fee)s. You will then send the documents requested, then pay the fee.",
    "iba n'a pas pu confirmer le paiement des frais de votre demande de visa %(ref)s.": "IBA could not confirm the fee payment for your visa application %(ref)s.",
    "iba ne traite pas encore ce visa en ligne : contactez-nous.": "IBA does not handle this visa online yet: contact us.",
    "iba - demande de visa %(ref)s : %(st)s": "IBA — Visa application %(ref)s: %(st)s",
    "iba - paiement non confirme, demande de visa %(ref)s": "IBA — Payment not confirmed, visa application %(ref)s",
    "important :": "Important:",
    "impossible de creer la demande. reessayez.": "The application could not be created. Please try again.",
    "informations verifiees par iba le %(date)s.": "Information checked by IBA on %(date)s.",
    "j'ai compris : le paiement ne garantit pas l'obtention du visa. la decision appartient exclusivement aux autorites du pays d'accueil. les frais verses a iba ne sont pas remboursables.": "I understand: payment does not guarantee the visa. The decision rests solely with the authorities of the host country. Fees paid to IBA are non-refundable.",
    "j'ai envoye les documents demandes": "I have sent the documents requested",
    "j'ai paye : envoyer ma demande a iba": "I have paid: send my application to IBA",
    "joignez le visa obtenu.": "Attach the visa obtained.",
    "la date d'arrivee est deja passee.": "The arrival date has already passed.",
    "la date de depart est avant la date d'arrivee.": "The departure date is before the arrival date.",
    "merci ! iba verifie votre paiement puis traite votre demande.": "Thank you! IBA is checking your payment and will then process your application.",
    "merci : iba reprend le traitement de votre demande.": "Thank you: IBA is resuming the processing of your application.",
    "mes demandes de visa": "My visa applications",
    "message d'iba :": "Message from IBA:",
    "nom du voyageur (comme sur le passeport)": "Traveller's last name (as on the passport)",
    "paiement en cours de verification": "Payment being checked",
    "payer les frais iba : %(fee)s": "Pay the IBA fee: %(fee)s",
    "pays": "Country",
    "pensez a reporter les dates du visa dans votre carnet de voyage :": "Remember to enter the visa dates in your travel notebook:",
    "procedure": "Procedure",
    "prenom du voyageur (comme sur le passeport)": "Traveller's first name (as on the passport)",
    "rappel : l'octroi du visa appartient exclusivement aux autorites du pays d'accueil. les frais verses a iba ne sont pas remboursables.": "Reminder: granting the visa rests solely with the authorities of the host country. Fees paid to IBA are non-refundable.",
    "rechercher un pays": "Search for a country",
    "remplacer": "Replace",
    "recue, en traitement par iba": "Received, being processed by IBA",
    "reference": "Reference",
    "reservation iba liee (facultatif)": "Linked IBA booking (optional)",
    "suivre la demande :": "Follow the application:",
    "tous les pays": "All countries",
    "telecharger mon visa": "Download my visa",
    "un fichier par document : pdf, jpg ou png, 4 mo maximum.": "One file per document: PDF, JPG or PNG, 4 MB maximum.",
    "visa": "Visa",
    "visa accorde": "Visa granted",
    "visa refuse": "Visa refused",
    "visas et conditions d'entree": "Visas and entry requirements",
    "votre demande de visa %(ref)s (%(country)s) : %(st)s.": "Your visa application %(ref)s (%(country)s): %(st)s.",
    "voyageur": "Traveller",
    "facultatif": "optional",
    "le paiement des frais ne garantit pas l'obtention du visa. l'octroi du visa est reserve exclusivement aux autorites du pays d'accueil. les frais verses a iba ne sont pas remboursables.": "paying the fee does not guarantee the visa. Granting the visa rests solely with the authorities of the host country. Fees paid to IBA are non-refundable.",
    "recu le %(date)s": "received on %(date)s",
    "sejour de %(days)s jours maximum": "stay of %(days)s days maximum",
    "ecrivez un message au client (documents attendus ou motif).": "Write a message to the customer (documents expected or reason).",
    "visas": "Visas",
    "besoin d'aide ?": "Need help?",
    "bonjour iba, j'ai besoin d'aide sur cette page :": "Hello IBA, I need help on this page:",
    "discuter avec un conseiller": "Chat with an agent",
    "un conseiller iba peut vous guider sur whatsapp.": "An IBA agent can guide you on WhatsApp.",
    "le paiement en ligne est momentanement indisponible. reessayez plus tard ou choisissez un autre moyen de paiement.": "Online payment is temporarily unavailable. Try again later or choose another payment method.",
    "le paiement en ligne n'a pas abouti.": "The online payment did not go through.",
    "le paiement en ligne n'a pas abouti. vous pouvez reessayer ou choisir un autre moyen de paiement.": "The online payment did not go through. You can try again or choose another payment method.",
    "le prestataire de paiement n'a pas repondu.": "The payment provider did not respond.",
    "paiement en ligne abandonne.": "Online payment abandoned.",
    "paiement impossible.": "Payment not possible.",
    "paiement recu : iba le verifie et vous contacte rapidement.": "Payment received: IBA is checking it and will contact you shortly.",
    "paiement recu : merci ! votre recu est disponible.": "Payment received: thank you! Your receipt is available.",
    "votre paiement est en cours de confirmation par le prestataire. rechargez la page dans quelques instants.": "Your payment is being confirmed by the provider. Reload the page in a few moments.",
    "continuer le paiement": "Continue the payment",
    "paiement en ligne securise : vous serez redirige vers le prestataire.": "Secure online payment: you will be sent to the provider.",
    "un paiement en ligne est en cours (commence a %(time)s). terminez-le sur la page du prestataire, ou reessayez dans quelques minutes.": "An online payment is in progress (started at %(time)s). Finish it on the provider's page, or try again in a few minutes.",
    "un paiement en ligne est en cours pour cette reservation.": "An online payment is in progress for this booking.",
    "voir ou il en est": "See its progress",
}


TRANS_RE = re.compile(
    r"""{%\s*trans\s+(?P<q>["'])(?P<text>(?:\\.|(?!\1).)*)(?P=q)(?:\s+as\s+\w+)?\s*%}"""
)
BLOCK_RE = re.compile(r"{%\s*blocktrans\b([^%]*)%}(.*?){%\s*endblocktrans\s*%}", re.S)
PY_RE = re.compile(r'(?<![A-Za-z0-9_])(?:gettext|_)\("((?:[^"\\]|\\.)*)"\)')


def unescape(value: str) -> str:
    return value.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def extract():
    singles, plurals = set(), {}
    for base in SOURCE_DIRS:
        for path in base.rglob("*"):
            if not path.is_file() or "migrations" in path.parts:
                continue
            if path.suffix not in {".html", ".py", ".txt"}:
                continue
            text = path.read_text(encoding="utf-8")
            for match in TRANS_RE.finditer(text):
                singles.add(unescape(match.group("text")))
            for match in BLOCK_RE.finditer(text):
                header, body = match.group(1), match.group(2)
                if "count " in header:
                    if "{% plural %}" not in body:
                        continue
                    singular, plural = body.split("{% plural %}", 1)
                    plurals[blocktrans_text(singular.strip())] = blocktrans_text(plural.strip())
                else:
                    singles.add(blocktrans_text(body.strip()))
            for match in PY_RE.finditer(text):
                singles.add(unescape(match.group(1)))
    return singles, plurals


_LOOKUP = None


def translate(msgid: str):
    global _LOOKUP
    if _LOOKUP is None:
        _LOOKUP = {norm(key): value for key, value in TRANSLATIONS.items()}
    return _LOOKUP.get(norm(msgid))


def po_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace('"', '\\"')
                .replace("\n", "\\n").replace("\t", "\\t"))


def build():
    singles, plurals = extract()
    entries = []
    missing = []

    for msgid in sorted(singles):
        msgstr = translate(msgid)
        if msgstr is None:
            missing.append(msgid)
            msgstr = ""
        entries.append((msgid, None, [VAR_RE.sub(lambda match: f"%({match.group(1)})s", msgstr)]))

    for singular, plural in sorted(plurals.items()):
        en_singular = translate(singular)
        en_plural = translate(plural)
        if en_singular is None:
            missing.append(singular)
            en_singular = ""
        if en_plural is None:
            missing.append(plural)
            en_plural = ""
        en_singular = VAR_RE.sub(lambda match: f"%({match.group(1)})s", en_singular)
        en_plural = VAR_RE.sub(lambda match: f"%({match.group(1)})s", en_plural)
        entries.append((singular, plural, [en_singular, en_plural]))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_po(OUT_DIR / "django.po", entries)
    write_mo(OUT_DIR / "django.mo", entries)
    print(f"Wrote {len(entries)} entries to {OUT_DIR}")
    if missing:
        print(f"{len(missing)} untranslated msgid(s):")
        for msgid in missing:
            print("  -", msgid.replace("\n", " "))
        return 1
    return 0


def write_po(path: Path, entries):
    lines = [
        'msgid ""',
        'msgstr ""',
        '"Project-Id-Version: IBA\\n"',
        '"Language: en\\n"',
        '"MIME-Version: 1.0\\n"',
        '"Content-Type: text/plain; charset=UTF-8\\n"',
        '"Content-Transfer-Encoding: 8bit\\n"',
        '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"',
        "",
    ]
    for msgid, plural, msgstrs in entries:
        lines.append(f'msgid "{po_escape(msgid)}"')
        if plural is not None:
            lines.append(f'msgid_plural "{po_escape(plural)}"')
            for index, value in enumerate(msgstrs):
                lines.append(f'msgstr[{index}] "{po_escape(value)}"')
        else:
            lines.append(f'msgstr "{po_escape(msgstrs[0])}"')
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_mo(path: Path, entries):
    pairs = []
    for msgid, plural, msgstrs in entries:
        if plural is not None:
            key = msgid + "\0" + plural
            value = "\0".join(msgstrs)
        else:
            key = msgid
            value = msgstrs[0]
        pairs.append((key.encode("utf-8"), value.encode("utf-8")))
    pairs.append((b"", b"Content-Type: text/plain; charset=UTF-8\nLanguage: en\n"
                        b"Plural-Forms: nplurals=2; plural=(n != 1);\n"))
    pairs.sort(key=lambda pair: pair[0])

    key_blob = b""
    value_blob = b""
    key_table = []
    value_table = []
    for key, value in pairs:
        key_table.append((len(key_blob), len(key)))
        key_blob += key + b"\0"
        value_table.append((len(value_blob), len(value)))
        value_blob += value + b"\0"

    count = len(pairs)
    key_table_offset = 28
    value_table_offset = key_table_offset + 8 * count
    key_blob_offset = value_table_offset + 8 * count
    value_blob_offset = key_blob_offset + len(key_blob)

    output = struct.pack("<7I", 0x950412DE, 0, count, key_table_offset,
                         value_table_offset, 0, 0)
    for offset, length in key_table:
        output += struct.pack("<2I", length, key_blob_offset + offset)
    for offset, length in value_table:
        output += struct.pack("<2I", length, value_blob_offset + offset)
    output += key_blob + value_blob
    path.write_bytes(output)


if __name__ == "__main__":
    sys.exit(build())
