"""Zero-cost clarification gate for common high-ambiguity hotel requests.

The general router handles ambiguity in any language in its existing model
call.  This service catches the most frequent cases before routing, avoiding a
router, SQL-generation, database and synthesis call when the guest has not yet
said what they actually want.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional
import re
import unicodedata


@dataclass(frozen=True)
class ClarificationDecision:
    intent: str
    question: str
    missing_fields: List[str]
    suggestions: List[str]
    reason: str


class ClarificationService:
    """Detect a few precise ambiguity patterns without an LLM call."""

    _TEXT: Dict[str, Dict[str, object]] = {
        "tr": {
            "menu": "Hangi menüyü görmek istersiniz: ana restoran kahvaltı, öğle veya akşam menüsü; a-la-carte restoran; bar; yoksa oda servisi?",
            "meal": "Ana restoranın hangi öğün menüsünü görmek istersiniz: kahvaltı, öğle yemeği, akşam yemeği veya gece atıştırmalığı?",
            "recommendation": "Size uygun bir öneri yapabilmem için kiminle olduğunuzu (varsa çocukların yaşları), ne zaman müsait olduğunuzu ve ilgi alanınızı söyler misiniz?",
            "reservation": "Rezervasyonunuzu güvenli biçimde bulabilmem için rezervasyon kodunuzu ve rezervasyondaki soyadınızı paylaşır mısınız? Lütfen telefon veya e-posta göndermeyin.",
            "menu_options": ["Ana restoran", "A-la-carte", "Bar menüsü", "Oda servisi"],
            "recommendation_options": ["Aile ve çocuk", "Spor ve wellness", "Yeme-içme", "Akşam eğlencesi"],
        },
        "en": {
            "menu": "Which menu would you like to see: the main restaurant's breakfast, lunch or dinner menu; an à-la-carte restaurant; a bar; or room service?",
            "meal": "Which main-restaurant meal menu would you like: breakfast, lunch, dinner, or the late-night snack?",
            "recommendation": "To tailor the recommendation, who are you with (including children's ages), when are you free, and what are you interested in?",
            "reservation": "To find your booking securely, please share the reservation code and surname on the booking. Please do not send a phone number or email address.",
            "menu_options": ["Main restaurant", "À-la-carte", "Bar menu", "Room service"],
            "recommendation_options": ["Family & kids", "Sports & wellness", "Food & drink", "Evening entertainment"],
        },
        "de": {
            "menu": "Welche Speisekarte möchten Sie sehen: Frühstück, Mittag- oder Abendessen im Hauptrestaurant, ein À-la-carte-Restaurant, eine Bar oder den Zimmerservice?",
            "meal": "Welche Mahlzeit im Hauptrestaurant meinen Sie: Frühstück, Mittagessen, Abendessen oder den Mitternachtssnack?",
            "recommendation": "Damit ich passend empfehlen kann: Mit wem reisen Sie (gegebenenfalls Alter der Kinder), wann haben Sie Zeit und wofür interessieren Sie sich?",
            "reservation": "Für eine sichere Buchungssuche benötige ich den Reservierungscode und den Nachnamen der Buchung. Bitte senden Sie keine Telefonnummer oder E-Mail-Adresse.",
            "menu_options": ["Hauptrestaurant", "À-la-carte", "Barkarte", "Zimmerservice"],
            "recommendation_options": ["Familie & Kinder", "Sport & Wellness", "Essen & Trinken", "Abendunterhaltung"],
        },
        "ru": {
            "menu": "Какое меню вас интересует: завтрак, обед или ужин в главном ресторане, ресторан à la carte, бар или обслуживание номеров?",
            "meal": "Какое меню главного ресторана вас интересует: завтрак, обед, ужин или поздний перекус?",
            "recommendation": "Чтобы подобрать подходящий вариант, скажите, с кем вы отдыхаете (и возраст детей), когда вы свободны и что вам интересно?",
            "reservation": "Для безопасного поиска укажите код бронирования и фамилию в брони. Не отправляйте номер телефона или адрес электронной почты.",
            "menu_options": ["Главный ресторан", "À la carte", "Меню бара", "Обслуживание номеров"],
            "recommendation_options": ["Семья и дети", "Спорт и wellness", "Еда и напитки", "Вечерние развлечения"],
        },
        "fr": {
            "menu": "Quel menu souhaitez-vous consulter : petit-déjeuner, déjeuner ou dîner du restaurant principal, restaurant à la carte, bar ou service en chambre ?",
            "meal": "Quel repas du restaurant principal souhaitez-vous consulter : petit-déjeuner, déjeuner, dîner ou collation tardive ?",
            "recommendation": "Pour vous conseiller au mieux, avec qui voyagez-vous (et l’âge des enfants), quand êtes-vous disponible et quels sont vos centres d’intérêt ?",
            "reservation": "Pour retrouver votre réservation en toute sécurité, indiquez le code de réservation et le nom de famille associé. N’envoyez ni téléphone ni e-mail.",
            "menu_options": ["Restaurant principal", "À la carte", "Bar", "Service en chambre"],
            "recommendation_options": ["Famille et enfants", "Sport et bien-être", "Gastronomie", "Soirée"],
        },
        "es": {
            "menu": "¿Qué menú desea ver: desayuno, almuerzo o cena del restaurante principal, restaurante a la carta, bar o servicio de habitaciones?",
            "meal": "¿Qué comida del restaurante principal desea ver: desayuno, almuerzo, cena o tentempié nocturno?",
            "recommendation": "Para personalizar la recomendación, ¿con quién viaja (y qué edades tienen los niños), cuándo está disponible y qué le interesa?",
            "reservation": "Para localizar su reserva de forma segura, indique el código de reserva y el apellido. No envíe teléfono ni correo electrónico.",
            "menu_options": ["Restaurante principal", "A la carta", "Bar", "Servicio de habitaciones"],
            "recommendation_options": ["Familia y niños", "Deporte y bienestar", "Comida y bebida", "Entretenimiento nocturno"],
        },
        "it": {
            "menu": "Quale menù desidera vedere: colazione, pranzo o cena del ristorante principale, ristorante à la carte, bar o servizio in camera?",
            "meal": "Quale pasto del ristorante principale desidera vedere: colazione, pranzo, cena o spuntino notturno?",
            "recommendation": "Per una proposta adatta, con chi viaggia (ed età dei bambini), quando è libero e quali sono i suoi interessi?",
            "reservation": "Per cercare la prenotazione in sicurezza, indichi il codice di prenotazione e il cognome. Non invii telefono o e-mail.",
            "menu_options": ["Ristorante principale", "À la carte", "Bar", "Servizio in camera"],
            "recommendation_options": ["Famiglia e bambini", "Sport e benessere", "Cibo e bevande", "Intrattenimento serale"],
        },
        "ar": {
            "menu": "أي قائمة ترغب في رؤيتها: إفطار أو غداء أو عشاء المطعم الرئيسي، مطعم حسب الطلب، البار، أم خدمة الغرف؟",
            "meal": "أي وجبة في المطعم الرئيسي تقصد: الإفطار أم الغداء أم العشاء أم الوجبة الخفيفة الليلية؟",
            "recommendation": "لأقترح ما يناسبك، مع من تسافر (وأعمار الأطفال إن وجدوا)، ومتى تكون متاحًا، وما اهتماماتك؟",
            "reservation": "للبحث الآمن عن الحجز، يرجى إرسال رمز الحجز واسم العائلة المسجل. لا ترسل رقم الهاتف أو البريد الإلكتروني.",
            "menu_options": ["المطعم الرئيسي", "حسب الطلب", "قائمة البار", "خدمة الغرف"],
            "recommendation_options": ["العائلة والأطفال", "الرياضة والعافية", "الطعام والشراب", "الترفيه المسائي"],
        },
    }

    _MENU_WORDS = (
        "menü", "menu", "speisekarte", "меню", "carte", "menú", "menù", "قائمة"
    )
    _BROAD_WORDS = (
        "ne var", "neler var", "what is on", "what's on", "what do you have",
        "was gibt", "was steht", "что есть", "qu'y a", "que hay", "qué hay", "cosa c'è",
        "ماذا يوجد", "show me", "göster", "list", "liste"
    )
    _VENUE_WORDS = (
        "a la carte", "à la carte", "alacarte", "snack", "bar", "pub",
        "room service", "oda servisi", "zimmerservice", "обслуживан", "service en chambre",
        "servicio de habitaciones", "servizio in camera", "خدمة الغرف"
    )
    _MAIN_RESTAURANT_WORDS = (
        "ana restoran", "main restaurant", "hauptrestaurant", "главн", "restaurant principal",
        "restaurante principal", "ristorante principale", "المطعم الرئيسي"
    )
    _MEAL_WORDS = (
        "kahvalt", "breakfast", "frühstück", "завтрак", "petit-déjeuner", "desayuno", "colazione", "إفطار",
        "öğle", "lunch", "mittag", "обед", "déjeuner", "almuerzo", "pranzo", "غداء",
        "akşam", "dinner", "abendessen", "ужин", "dîner", "cena", "عشاء", "night snack", "gece"
    )
    _RECOMMENDATION_PHRASES = (
        "etkinlik öner", "aktivite öner", "bana öner", "recommend an activity", "suggest an activity",
        "what should i do", "aktivität empfehlen", "empfehlen sie", "посоветуй", "что порекомендуете",
        "recommandez", "que recommandez", "recomienda", "qué me recomienda", "consiglia", "اقترح", "ماذا تنصح"
    )
    _RESERVATION_LOOKUP_PHRASES = (
        "rezervasyonum", "rezervasyonumu", "my reservation", "my booking", "check my booking",
        "meine buchung", "meine reservierung", "мое бронирование", "моё бронирование",
        "ma réservation", "mi reserva", "la mia prenotazione", "حجزي"
    )
    _REPLY_INSTRUCTION_RE = re.compile(
        r"\(\s*(?:lütfen türkçe yanıt ver|bitte antworte auf deutsch|пожалуйста,\s*отвечай по-русски)\.?\s*\)",
        flags=re.IGNORECASE,
    )
    _MAIN_MENU_FILLER = frozenset({
        "ana", "restoran", "restorani", "restoranin", "restoranda", "restorant",
        "restourant", "main", "restaurant", "hauptrestaurant",
        "menu", "menusu", "menusunu", "menunuz", "menunuzu", "menude", "menudeki",
        "menuler", "menuleri", "menus", "speisekarte",
        "nedir", "ne", "neler", "nasil", "var", "mi", "mu", "acaba",
        "gorebilir", "gorebilirim", "miyim", "paylasir", "soyler", "yazar",
        "atar", "verir", "misin", "musun", "misiniz", "musunuz",
        "alabilir", "alabilirim", "ogrenebilir", "ogrenebilirim",
        "istiyorum", "bakabilir", "hakkinda", "bilgi", "lutfen", "bana", "bize",
        "goster", "gosterir", "listele", "liste",
        "what", "whats", "is", "are", "the", "of", "in", "on", "for", "at",
        "can", "could", "i", "we", "see", "get", "view", "show", "me", "us",
        "tell", "about", "your", "our", "please", "do", "you", "have",
        "was", "ist", "das", "im", "vom", "bitte", "zeigen", "sie", "mir",
    })

    @staticmethod
    def _contains(text: str, words) -> bool:
        return any(word in text for word in words)

    @classmethod
    def _is_bare_main_menu_request(cls, text: str) -> bool:
        cleaned = cls._REPLY_INSTRUCTION_RE.sub(" ", text or "")
        normalized = unicodedata.normalize("NFKD", cleaned.casefold())
        folded = "".join(
            ch for ch in normalized if not unicodedata.combining(ch)
        ).replace("\u0131", "i")
        tokens = re.findall(r"[^\W_]+", folded, flags=re.UNICODE)
        return bool(tokens) and all(token in cls._MAIN_MENU_FILLER for token in tokens)

    def evaluate(
        self,
        message: str,
        standalone_query: str,
        language: str,
        has_resolved_venue: bool = False,
    ) -> Optional[ClarificationDecision]:
        """Return a decision only when ambiguity is high and certain."""
        labels = self._TEXT.get(language)
        if not labels:
            # The LLM router will produce a question in the exact guest language.
            return None

        text = re.sub(r"\s+", " ", (standalone_query or message).casefold()).strip()

        is_main = self._contains(text, self._MAIN_RESTAURANT_WORDS)
        has_meal = self._contains(text, self._MEAL_WORDS)
        if self._contains(text, self._MENU_WORDS):
            if is_main and not has_meal and (
                self._contains(text, self._BROAD_WORDS)
                or self._is_bare_main_menu_request(text)
            ):
                return ClarificationDecision(
                    "restaurant_query", str(labels["meal"]), ["meal"],
                    list(labels["menu_options"]), "main restaurant meal is missing"
                )
            if self._contains(text, self._BROAD_WORDS):
                # A live DB catalog match is authoritative. Do not ask the guest
                # to repeat a venue they already named (for example Steak Alakart).
                has_specific_venue = has_resolved_venue or self._contains(text, self._VENUE_WORDS)
                if not has_specific_venue and not (is_main and has_meal):
                    return ClarificationDecision(
                        "restaurant_query", str(labels["menu"]), ["venue", "meal"],
                        list(labels["menu_options"]), "menu scope is missing"
                    )

        # Recommendations are discovery requests: query available records first.
        # Missing preferences are optional unless a later transaction requires them.
        if self._contains(text, self._RECOMMENDATION_PHRASES):
            return None

        if self._contains(text, self._RECOMMENDATION_PHRASES) and len(text.split()) <= 7:
            return ClarificationDecision(
                "recommendation_query", str(labels["recommendation"]),
                ["party", "time", "interests"], list(labels["recommendation_options"]),
                "recommendation preferences are missing"
            )

        if self._contains(text, self._RESERVATION_LOOKUP_PHRASES):
            # Live reservation codes are alphanumeric and normally contain at
            # least one digit.  Both code and surname are required by policy.
            has_code = bool(re.search(r"\b(?=[a-z0-9-]{5,}\b)(?=[a-z0-9-]*\d)[a-z0-9-]+\b", text))
            surname_markers = ("soyad", "surname", "nachname", "фамил", "nom", "apellido", "cognome", "العائلة")
            has_surname = self._contains(text, surname_markers)
            if not (has_code and has_surname):
                return ClarificationDecision(
                    "reservation_query", str(labels["reservation"]),
                    [field for field, found in (("reservation_code", has_code), ("surname", has_surname)) if not found],
                    [], "secure reservation identity fields are missing"
                )

        return None

