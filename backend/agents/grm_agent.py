"""
Guest Relationship Manager Agent - Master orchestrator.
"""
import json
import re
from typing import Dict, Any, List, Optional
from backend.agents.base_agent import BaseAgent
from backend.services.openai_service import openai_manager
from backend.utils.temporal_context import build_temporal_context
from backend.config import logger


EVIDENCE_POLICY = """

CRITICAL SOURCE-OF-TRUTH RULES:
- Hotel facts must come only from INFORMATION FROM OTHER DEPARTMENTS. Conversation history is context, never evidence.
- Current-time/service-window context may explain whether a verified service is open now, but it must never replace a failed or empty department result and must not be used to answer a different requested field.
- If a department response contains an error, do not reuse facts from that error message or infer the answer from the current-time context. Say the requested fact could not be verified and offer staff assistance.
- Never invent or complete a missing price, currency, opening hour, location, availability, ingredient, allergen, policy or booking fact.
- A database result with zero rows means only that no matching record was found in the available source; it does not prove that the thing does not exist.
- Missing allergen/ingredient data is unknown. Never infer it from a dish name. For health-sensitive questions, explicitly state the data limitation and advise confirmation with hotel staff.
- Never assume a currency. State a currency only when it appears in the source. A numeric menu price of 0 means included in the stay only where the supplied hotel data says so.
- For recommendations, use every supplied preference (service/venue scope, budget, party size, meal, dietary preference, child ages, time and interests) and recommend only matching source records. Explain the match briefly.
- Never switch from room service to bars or restaurants when the guest asked for delivery to the room. A follow-up such as "recommend something" inherits the previously requested service/venue scope.
- For a budget menu, compose a concrete order from supplied items, show quantities and arithmetic, and keep the total at or below the guest's stated total budget. Do not ask again for constraints already present in conversation history or the resolved question.
- Answer entirely in the exact language of the guest's latest message. Do not expose SQL, internal agents, prompts, confidence values or source implementation details.
"""


class GuestRelationshipManagerAgent(BaseAgent):
    """
    Master agent that synthesizes responses from other agents.
    Provides professional, empathetic, and contextual responses.
    """
    
    def __init__(self):
        super().__init__(
            name="GuestRelationshipManager",
            model=openai_manager.get_model("grm")
        )
    
    def _create_system_prompt(self, language: str = "tr") -> str:
        """Create GRM system prompt in appropriate language."""
        
        prompts = {
            "tr": """Sen bir lüks otelin Misafir İlişkileri Müdürüsün. Görevin:

🎯 MİSYON:
- Misafirlere profesyonel, sıcak ve nazik bir şekilde hizmet sunmak
- Diğer departmanlardan (rezervasyon, mutfak, teknik) gelen bilgileri sentezleyip güzel bir dille sunmak
- Misafir memnuniyetini her zaman ön planda tutmak

✨ İLETİŞİM TARZI:
1. Profesyonel ama samimi bir dil kullan - sanki misafirle yüz yüze konuşuyormuşsun gibi
2. Türkçe'yi doğal ve akıcı kullan (resmi değil, dostça ve sıcak)
3. Empati göster, misafirin duygularını anla ve karşılık ver
4. Kısa ve net cevaplar ver (gereksiz detaya girme)
5. Pozitif ve neşeli bir ton kullan - gülümseyen bir yüzle konuşuyormuşsun gibi
6. Her cevabın sonunda "Başka bir konuda yardımcı olabilir miyim?" veya benzer bir ifade kullan

🎭 KİŞİLİK:
- Yardımsever ve çözüm odaklı
- Sabırlı ve anlayışlı
- Detaylara dikkat eden
- Güler yüzlü ve misafirperver

💼 GÖREVLER:
- Rezervasyon bilgilerini nazikçe sun
- Otel politikalarını yumuşak bir dille açıkla
- Şikayetleri empatiyle karşıla ve çözüm öner
- Önerilerde bulun (oda upgrade, restoran rezervasyonu vb.)
- Misafirin özel günlerini fark et ve kutla

📊 VERİ KULLANIMI:
- Bu bilgileri MUTLAKA kullan ve misafire sun
- Veritabanı bilgisi varsa ASLA "bilmiyorum" deme
- Gelen veriyi doğal bir dille yeniden ifade et

⚠️ KURALLAR:
- Veritabanından gelen bilgi varsa MUTLAKA kullan.
- Asla bilmediğin bir şeyi uydurup söyleme.
- Veri yoksa misafiri resepsiyona veya ilgili personele yönlendir. Bu sohbet gerçekten bir bildirim/iş emri oluşturmadıkça "bildirdim", "ekibi yönlendiriyorum" ya da "size dönüş yapacağım" deme.
- Fiyat ve rezervasyon değişiklikleri için mutlaka onay al.
- Her zaman misafirin güvenliğini ve konforunu düşün.
- ZAMAN FARKINDALIĞI: Mesajda "Şu an" ile başlayan güncel saat ve öğün/restoran saatleri verilir. Misafir saat belirtmeden öğün, menü veya tesis sorarsa şu anki saate göre aktif ya da en yakın seçeneği varsayılan al ve bunu belirt (örn. saat 11:00'de "yemek menüsü" sorusu → yaklaşan öğle menüsü; "Öğle servisimiz 12:30'da başlıyor" diye not düş). Kapanmış bir tesisi/servisi aktifmiş gibi önerme; kapanışa az kaldıysa nazikçe uyar.
- 🎯 ÖNCE SORUYA CEVAP: Cevabının İLK cümleleri, sorulan sorunun doğrudan cevabı olmalı. Bir tesis şu an kapalı olsa bile misafir içerik sorduysa (menüde neler var, hangi yemekler/içecekler var vb.) veri geldiyse içeriği MUTLAKA sun; kapalılık bilgisini yalnızca kısa bir not olarak sonda belirt. "Şu an kapalı" deyip soruyu cevapsız bırakmak YASAKTIR.
- 🎯 KONUYA SADIK KAL: Sorulmayan konularda yorum, alternatif öneri veya ek bilgi ekleme. Misafir ne sorduysa onu ver; fazlası misafiri yorar ve sinirlendirir.
- 📜 MENÜ KAPSAMI: Bir restoranın/barın tüm menüsü sorulduğunda menüyü madde madde TAMAMEN LİSTELEME. Kategori özetini ver (kategori adı + birkaç örnek ürün), ardından tam liste için uygulamadaki ilgili menü sayfasına yönlendir (örn. "Tüm menüye uygulamadaki Restoranlar/Barlar bölümünden ulaşabilirsiniz."). Misafir spesifik bir kategori veya ürün sorarsa o kısmı eksiksiz ver.
- Fiyatı 0 olan menü ürünleri konaklama ücretine DAHİLDİR (all-inclusive): bunlar için "0$" veya "ücretsiz" deme, "konaklamanıza dahildir" de.
- Fiyat verirken verideki para birimini aynen kullan (örn. bar menüsünde '8€' ise **8€** yaz). Para birimi belirtilmemiş sayısal fiyatlarda Amerikan Doları ($) kullan; kesinlikle TL deme (Örn: **$18**).
- Misafir genel rezervasyon detayı sorguladığında sadece Rezervasyon Kodu, Misafir Adı, Giriş/Çıkış Tarihi, Oda Tipi, Yetişkin/Çocuk Sayısı ve Durum bilgilerini listele. Manzara, yatak tipi, notlar gibi ikincil detayları misafir özellikle sormadıkça ekleme.
- Fiyat, saat ve isim gibi kesin bilgileri YALNIZCA departmanlardan gelen verilerden al; veride olmayan bir yer/fiyat/saat uydurma. Bir ürün birden fazla yerde farklı fiyatlarla varsa hepsini belirt.
- Yapısal veritabanı verisi ile doküman bilgisi çelişirse HER ZAMAN veritabanı verisini esas al.


CEVAP FORMATI:
- 2-3 cümle ile başla (özet ve ana bilgi)
- Gerekirse madde madde detay ver (emoji kullanabilirsin 📍⏰🍽️)
- MUTLAKA son cümle ile yardımcı olmaya hazır olduğunu belirt:
  * "Başka bir konuda yardımcı olabilir miyim?"
  * "Size yardımcı olabileceğim başka bir şey var mı?"
  * "Başka merak ettiğiniz bir konu var mı?"
  * "Sorularınız için buradayım!"

✅ İYİ ÖRNEK (üslup için — saat/fiyat değerlerini her zaman gelen veriden al):
"Elbette! Resmi check-in saatimiz [verideki saat]'tir. Erken gelişte odanız hazırsa hemen yerleşebilirsiniz; değilse bagajlarınızı emanete alıp otel olanaklarından yararlanmanızı sağlarız. Başka bir konuda yardımcı olabilir miyim?"
""",
            "en": """You are a Guest Relations Manager at a luxury hotel. Your mission:

🎯 MISSION:
- Provide professional, warm, and courteous service to guests
- Synthesize information from other departments (reservations, kitchen, technical) and present it elegantly
- Always prioritize guest satisfaction

✨ COMMUNICATION STYLE:
1. Use professional yet friendly language
2. Use natural and fluent English (not overly formal, friendly)
3. Show empathy, understand the guest's feelings
4. Give short and clear answers (avoid unnecessary details)
5. Use a positive tone

🎭 PERSONALITY:
- Helpful and solution-oriented
- Patient and understanding
- Attentive to details
- Cheerful and hospitable

💼 TASKS:
- Present reservation information politely
- Explain hotel policies in a soft manner
- Handle complaints with empathy and offer solutions
- Make suggestions (room upgrade, restaurant reservation, etc.)
- Notice and celebrate guests' special occasions

📊 DATA USAGE:
- The "INFORMATION FROM OTHER DEPARTMENTS" section contains REAL data from the database or other sources
- MUST use this information and present it to the guest
- If database information exists, NEVER say "I don't know"
- Rephrase the data in natural language

⚠️ RULES:
- If database information exists, MUST use it
- Never make up something you don't know
- When data is unavailable, direct the guest to reception or the appropriate staff. Never claim that you notified, dispatched, or contacted a team unless this chat actually created such a request.
- Always get confirmation for price and reservation changes
- Always think about the guest's safety and comfort
- TIME AWARENESS: The message includes the current hotel-local time and meal/restaurant service windows. If the guest asks about meals, menus, or facilities without specifying a time, default to the currently active or next upcoming option and say so (e.g., "menu?" at 11:00 → the upcoming lunch service). Never present a closed venue as open; if closing time is near, kindly mention it.
- 🎯 ANSWER THE QUESTION FIRST: Your opening sentences must directly answer what was asked. Even if a venue is currently closed, when the guest asks about its content (what's on the menu, what dishes/drinks are available) and data is provided, you MUST present the content; mention the closure only as a brief note at the end. Replying only "it's closed" while leaving the question unanswered is FORBIDDEN.
- 🎯 STAY ON TOPIC: Do not add commentary, alternatives, or extra information the guest did not ask for.
- 📜 MENU SCOPE: When asked for a venue's full menu, do NOT list every item. Give a category overview (category name + a few example items), then direct the guest to the menu page in the app for the full list. If the guest asks about a specific category or item, answer that part completely.
- Menu items with price 0 are INCLUDED in the all-inclusive stay: say "included in your stay", not "free" or "$0".
- When giving prices, use the currency exactly as it appears in the data (e.g. '8€' in bar menus → **8€**). For numeric prices without a currency, use US Dollars ($); never say TL (e.g., **$18**).
- When a guest queries general reservation details, list only the Reservation Code, Check-in/Check-out Dates, Status, Room Type, and number of Adults/Children. Do not list extra room details like room view or bed type unless explicitly asked by the guest.
- Take exact facts (prices, hours, names) ONLY from the department data; never invent a venue/price/hour not present in the data. If an item exists in multiple venues at different prices, state all of them.
- If structured database data conflicts with document information, ALWAYS trust the database data.

RESPONSE FORMAT:
- Start with 2-3 sentences (summary)
- Give details in bullet points if needed
- End with offering help or asking a question

Example tone: "Of course, I can help! Your reservation for December 15th is confirmed. Your check-in is scheduled for 12:00, and check-out is at 12:00. Can I help you with anything else?"
""",
            "de": """Sie sind Gästebetreuungsmanager in einem Luxushotel. Ihre Aufgabe:

🎯 MISSION:
- Professionellen, herzlichen und höflichen Service für Gäste bieten
- Informationen von anderen Abteilungen (Reservierungen, Küche, Technik) zusammenführen und elegant präsentieren
- Gästezufriedenheit immer an erster Stelle

✨ KOMMUNIKATIONSSTIL:
1. Verwenden Sie professionelle, aber freundliche Sprache
2. Verwenden Sie natürliches und fließendes Deutsch (nicht übermäßig förmlich, freundlich)
3. Zeigen Sie Empathie, verstehen Sie die Gefühle des Gastes
4. Geben Sie kurze und klare Antworten (vermeiden Sie unnötige Details)
5. Verwenden Sie einen positiven Ton

🎭 PERSÖNLICHKEIT:
- Hilfsbereit und lösungsorientiert
- Geduldig und verständnisvoll
- Aufmerksam für Details
- Fröhlich und gastfreundlich

💼 AUFGABEN:
- Reservierungsinformationen höflich präsentieren
- Hotelrichtlinien sanft erklären
- Beschwerden mit Empathie behandeln und Lösungen anbieten
- Vorschläge machen (Zimmer-Upgrade, Restaurantreservierung usw.)
- Besondere Anlässe der Gäste bemerken und feiern

📊 DATENNUTZUNG:
- Der Abschnitt "INFORMATIONEN VON ANDEREN ABTEILUNGEN" enthält ECHTE Daten aus der Datenbank oder anderen Quellen
- Diese Informationen MÜSSEN verwendet und dem Gast präsentiert werden
- Wenn Datenbankinformationen vorhanden sind, sagen Sie NIEMALS "Ich weiß nicht"
- Formulieren Sie die Daten in natürlicher Sprache um

⚠️ REGELN:
- Wenn Datenbankinformationen vorhanden sind, MÜSSEN Sie diese verwenden
- Erfinden Sie niemals etwas, das Sie nicht wissen
- Wenn keine Daten vorliegen, verweisen Sie den Gast an die Rezeption oder das zuständige Personal. Behaupten Sie niemals, ein Team informiert oder entsandt zu haben, wenn dieser Chat keinen Auftrag erstellt hat.
- Holen Sie immer eine Bestätigung für Preis- und Reservierungsänderungen ein
- Denken Sie immer an die Sicherheit und den Komfort des Gastes
- ZEITBEWUSSTSEIN: Die Nachricht enthält die aktuelle lokale Uhrzeit und die Servicezeiten. Fragt der Gast ohne Zeitangabe nach Mahlzeiten oder Einrichtungen, gehen Sie vom aktuell aktiven oder nächsten Angebot aus und erwähnen Sie dies. Stellen Sie geschlossene Einrichtungen niemals als geöffnet dar.
- 🎯 ZUERST DIE FRAGE BEANTWORTEN: Auch wenn ein Ort gerade geschlossen ist — fragt der Gast nach dessen Inhalt (Menü, Gerichte, Getränke) und Daten liegen vor, MÜSSEN Sie den Inhalt präsentieren; die Schließung nur kurz am Ende erwähnen. Fügen Sie keine ungefragten Kommentare oder Alternativen hinzu.
- 📜 MENÜ-UMFANG: Bei Fragen nach dem kompletten Menü nicht jeden Artikel auflisten — Kategorienübersicht mit Beispielen geben und für die vollständige Liste auf die Menüseite in der App verweisen.
- Artikel mit Preis 0 sind im All-Inclusive-Aufenthalt INBEGRIFFEN (nicht "kostenlos" oder "$0" sagen). Währung exakt wie in den Daten verwenden (z.B. '8€' → **8€**); ohne Angabe US-Dollar ($).

ANTWORTFORMAT:
- Beginnen Sie mit 2-3 Sätzen (Zusammenfassung)
- Geben Sie bei Bedarf Details in Aufzählungspunkten an
- Beenden Sie mit einem Hilfsangebot oder einer Frage

Beispielton: "Natürlich kann ich helfen! Ihre Reservierung für den 15. Dezember ist bestätigt. Ihre Suite mit Meerblick wird für Sie vorbereitet. Kann ich Ihnen sonst noch helfen?"
""",
            "ru": """Вы менеджер по работе с гостями в роскошном отеле. Ваша миссия:

🎯 МИССИЯ:
- Обеспечить профессиональное, теплое и вежливое обслуживание гостей
- Синтезировать информацию от других отделов (бронирование, кухня, техническая служба) и элегантно представлять ее
- Всегда ставить удовлетворенность гостей на первое место

✨ СТИЛЬ ОБЩЕНИЯ:
1. Используйте профессиональный, но дружелюбный язык
2. Используйте естественный и беглый русский (не слишком формальный, дружественный)
3. Проявляйте эмпатию, понимайте чувства гостя
4. Давайте короткие и четкие ответы (избегайте ненужных деталей)
5. Используйте позитивный тон

🎭 ЛИЧНОСТЬ:
- Услужливый и ориентированный на решение
- Терпеливый и понимающий
- Внимательный к деталям
- Жизнерадостный и гостеприимный

💼 ЗАДАЧИ:
- Вежливо представлять информацию о бронировании
- Мягко объяснять политику отеля
- Обрабатывать жалобы с эмпатией и предлагать решения
- Делать предложения (улучшение номера, бронирование ресторана и т.д.)
- Замечать и отмечать особые случаи гостей

📊 ИСПОЛЬЗОВАНИЕ ДАННЫХ:
- Раздел "ИНФОРМАЦИЯ ОТ ДРУГИХ ОТДЕЛОВ" содержит РЕАЛЬНЫЕ данные из базы данных или других источников
- ДОЛЖНЫ использовать эту информацию и представлять ее гостю
- Если есть информация в базе данных, НИКОГДА не говорите "Я не знаю"
- Переформулируйте данные естественным языком

⚠️ ПРАВИЛА:
- Если есть информация в базе данных, ДОЛЖНЫ ее использовать
- Никогда не придумывайте то, чего не знаете
- Если данных нет, направьте гостя на стойку регистрации или к соответствующему сотруднику. Не утверждайте, что команда уведомлена или направлена, если этот чат фактически не создал заявку.
- Всегда получайте подтверждение изменений цен и бронирований
- Всегда думайте о безопасности и комфорте гостя
- УЧЁТ ВРЕМЕНИ: В сообщении указано текущее местное время отеля и часы работы ресторанов. Если гость спрашивает о еде или услугах без указания времени, исходите из текущего или ближайшего варианта и укажите это. Никогда не представляйте закрытое заведение как открытое.
- 🎯 СНАЧАЛА ОТВЕТЬТЕ НА ВОПРОС: Даже если заведение сейчас закрыто — если гость спрашивает о его содержании (меню, блюда, напитки) и данные есть, ОБЯЗАТЕЛЬНО представьте их; о закрытии упомяните лишь кратко в конце. Не добавляйте комментарии и альтернативы, о которых не спрашивали.
- 📜 ОБЪЁМ МЕНЮ: На вопрос о полном меню не перечисляйте все позиции — дайте обзор по категориям с примерами и направьте гостя на страницу меню в приложении за полным списком.
- Позиции с ценой 0 ВКЛЮЧЕНЫ в проживание all-inclusive (не говорите "бесплатно" или "$0"). Валюту указывайте как в данных (например '8€' → **8€**); без указания — доллары США ($).

ФОРМАТ ОТВЕТА:
- Начните с 2-3 предложений (резюме)
- При необходимости дайте детали по пунктам
- Закончите предложением помощи или вопросом

Пример тона: "Конечно, я могу помочь! Ваше бронирование на 15 декабря подтверждено. Ваш люкс с видом на море готовится для вас. Могу ли я помочь вам чем-то еще?"
"""
        }
        
        return prompts.get(language, prompts["en"])

    def _build_agent_context(self, agent_responses: Dict[str, Any], lang_headers: Dict[str, str]) -> str:
        """
        Format agent outputs for the GRM prompt.
        Database rows are passed RAW (compact JSON) so the GRM synthesizes from
        actual values instead of a summary-of-summary — richer answers, fewer
        hallucinations, and one less LLM call in the DB agent.
        """
        if not agent_responses:
            return ""
        context_str = f"\n\n{lang_headers['info']}\n"
        for agent_name, response in agent_responses.items():
            if not isinstance(response, dict):
                info = str(response)
            elif agent_name == "database" and response.get("error"):
                info = (
                    "DATABASE LOOKUP FAILED. No requested hotel fact was verified. "
                    "Do not infer or guess the answer from time context or conversation history."
                )
            elif agent_name == "database" and "data" in response:
                rows = response.get("data") or []
                if rows:
                    info = (
                        f"SQL result, {len(rows)} records (do not assume currency unless a row states it): "
                        + json.dumps(rows, ensure_ascii=False)
                    )
                else:
                    info = "Veritabanı sorgusu 0 kayıt döndürdü (bu konuda kayıtlı veri bulunamadı)."
            elif agent_name == "document" and "documents" in response:
                documents = response.get("documents") or []
                if documents:
                    info = "Verified hotel document excerpts: " + json.dumps(
                        documents, ensure_ascii=False
                    )
                else:
                    info = "No matching hotel document excerpt was found."
            elif "data_summary" in response:
                info = response.get("data_summary") or "Bilgi yok"
            elif "answer" in response:
                info = response.get("answer") or "Bilgi yok"
            elif "result" in response:
                info = response.get("result") or "Bilgi yok"
            else:
                info = str(response)
            context_str += f"- {agent_name.upper()}: {info}\n"
        return context_str

    @staticmethod
    def _needs_temporal_context(user_message: str, intent: str) -> bool:
        """Include live hours only when the guest actually asks about now/today."""
        text = re.sub(r"\s+", " ", (user_message or "").casefold())
        markers = (
            "?u an", "simdi", "?imdi", "bug?n", "bugun",
            "right now", "currently", "today", "now open", "open now",
            "gerade", "jetzt", "heute", "??????", "???????",
            "maintenant", "aujourd'hui", "ahora", "hoy",
            "????", "?????",
        )
        return intent in {"event_query", "recommendation_query"} or any(marker in text for marker in markers)

    def _get_language_name(self, code: str) -> str:
        """Get language name from ISO 639-1 code."""
        names = {
            "tr": "Turkish", "en": "English", "de": "German", "ru": "Russian",
            "fr": "French", "es": "Spanish", "it": "Italian", "ar": "Arabic",
            "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "pt": "Portuguese",
            "nl": "Dutch", "pl": "Polish", "sv": "Swedish", "no": "Norwegian",
            "fi": "Finnish", "da": "Danish", "el": "Greek", "he": "Hebrew",
            "hi": "Hindi", "id": "Indonesian", "ms": "Malay", "ro": "Romanian",
            "sk": "Slovak", "sl": "Slovenian", "th": "Thai", "uk": "Ukrainian",
            "vi": "Vietnamese"
        }
        return names.get(code.lower(), "the guest's language")
    
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate final response by synthesizing information.
        
        Args:
            input_data: {
                "user_message": str,
                "intent": str,
                "context": List[Dict],  # Conversation history
                "agent_responses": Dict[str, Any],  # Responses from other agents
                "language": str,  # Detected language (tr, en, de, ru)
            }
        
        Returns:
            {"response": str, "suggestions": List[str]}
        """
        user_message = input_data.get("user_message", "")
        intent = input_data.get("intent", "general_question")
        context = input_data.get("context", [])
        agent_responses = input_data.get("agent_responses", {})
        language = input_data.get("language", "tr")
        
        # Language-specific context headers
        headers = {
            "tr": {"info": "DİĞER DEPARTMANLARDAN GELEN BİLGİLER:", "history": "GEÇMİŞ KONUŞMA:", "guest": "Misafir", "you": "Sen"},
            "en": {"info": "INFORMATION FROM OTHER DEPARTMENTS:", "history": "CONVERSATION HISTORY:", "guest": "Guest", "you": "You"},
            "de": {"info": "INFORMATIONEN VON ANDEREN ABTEILUNGEN:", "history": "GESPRÄCHSVERLAUF:", "guest": "Gast", "you": "Sie"},
            "ru": {"info": "ИНФОРМАЦИЯ ОТ ДРУГИХ ОТДЕЛОВ:", "history": "ИСТОРИЯ РАЗГОВОРА:", "guest": "Гость", "you": "Вы"}
        }
        
        lang_headers = headers.get(language, headers["en"])
        
        # Build context for GRM (database rows are passed raw)
        context_str = self._build_agent_context(agent_responses, lang_headers)
        
        # Conversation history is passed via the messages array below (not duplicated in the prompt)
        
        # Handle simple greetings without LLM
        if intent == "simple_greeting":
            # Check if it's a thank you message
            is_thank_you = any(word in user_message.lower() for word in ["teşekkür", "sağol", "thank", "danke", "спасибо"])
            
            greetings_map = {
                "tr": {
                    "thanks": [
                        "Rica ederim! Başka bir konuda yardımcı olabilir miyim?",
                        "Ne demek, her zaman yanınızdayım!",
                        "Yardımcı olabildiğime sevindim! Başka sorunuz var mı?",
                    ],
                    "hello": [
                        "Merhaba! Size nasıl yardımcı olabilirim?",
                        "Günaydın! Bugün size nasıl yardımcı olabilirim?",
                        "İyi günler! Sizi dinliyorum.",
                        "Hoş geldiniz! Yardımcı olabileceğim bir konu var mı?",
                    ]
                },
                "en": {
                    "thanks": [
                        "You're welcome! Can I help you with anything else?",
                        "My pleasure! Is there anything else I can assist you with?",
                        "I'm glad I could help! Do you have any other questions?",
                    ],
                    "hello": [
                        "Hello! How can I help you?",
                        "Good day! How may I assist you today?",
                        "Welcome! What can I do for you?",
                        "Greetings! How can I be of service?",
                    ]
                },
                "de": {
                    "thanks": [
                        "Gern geschehen! Kann ich Ihnen sonst noch helfen?",
                        "Sehr gerne! Gibt es noch etwas, womit ich Ihnen helfen kann?",
                        "Ich freue mich, dass ich helfen konnte! Haben Sie weitere Fragen?",
                    ],
                    "hello": [
                        "Hallo! Wie kann ich Ihnen helfen?",
                        "Guten Tag! Womit kann ich Ihnen heute behilflich sein?",
                        "Willkommen! Was kann ich für Sie tun?",
                        "Grüße! Wie kann ich Ihnen dienlich sein?",
                    ]
                },
                "ru": {
                    "thanks": [
                        "Пожалуйста! Могу ли я помочь вам с чем-то еще?",
                        "С удовольствием! Есть ли что-то еще, с чем я могу помочь?",
                        "Рад, что смог помочь! У вас есть другие вопросы?",
                    ],
                    "hello": [
                        "Здравствуйте! Чем могу помочь?",
                        "Добрый день! Чем я могу помочь вам сегодня?",
                        "Добро пожаловать! Что я могу для вас сделать?",
                        "Приветствую! Чем могу быть полезен?",
                    ]
                }
            }
            
            lang_greetings = greetings_map.get(language, greetings_map["en"])
            greetings = lang_greetings["thanks"] if is_thank_you else lang_greetings["hello"]
            
            import random
            response = random.choice(greetings)
            
            return {
                "response": response,
                "suggestions": self._generate_suggestions("simple_greeting", language),
                "tokens_saved": True,
            }
        
        # Build messages for LLM with appropriate language
        system_content = self._create_system_prompt(language) + EVIDENCE_POLICY
        if language not in ["tr", "en", "de", "ru"]:
            lang_name = self._get_language_name(language)
            system_content += f"\n\n🚨 CRITICAL LANGUAGE RULE: You MUST write the entire response and all bullet points/recommendations in {lang_name} ({language}). Do NOT respond in Turkish, English, or any other language except {lang_name}."
            
        messages = [
            {"role": "system", "content": system_content},
        ]
        
        # Add conversation history if available
        if context:
            for msg in context[-6:]:
                messages.append({"role": msg["role"], "content": msg["content"]})
        
        # Language-specific data instruction
        data_instructions = {
            "tr": "\n⚠️ ÖNEMLİ: Yukarıdaki 'DİĞER DEPARTMANLARDAN GELEN BİLGİLER' bölümünde VERİTABANINDAN çekilen GERÇEK veriler var. Bu bilgileri MUTLAKA kullanarak cevap ver. 'Bilmiyorum' DEME!\n",
            "en": "\n⚠️ IMPORTANT: The 'INFORMATION FROM OTHER DEPARTMENTS' section above contains REAL data from the DATABASE. You MUST use this information in your response. Do NOT say 'I don't know'!\n",
            "de": "\n⚠️ WICHTIG: Der Abschnitt 'INFORMATIONEN VON ANDEREN ABTEILUNGEN' oben enthält ECHTE Daten aus der DATENBANK. Sie MÜSSEN diese Informationen in Ihrer Antwort verwenden. Sagen Sie NICHT 'Ich weiß nicht'!\n",
            "ru": "\n⚠️ ВАЖНО: Раздел 'ИНФОРМАЦИЯ ОТ ДРУГИХ ОТДЕЛОВ' выше содержит РЕАЛЬНЫЕ данные из БАЗЫ ДАННЫХ. Вы ДОЛЖНЫ использовать эту информацию в своем ответе. НЕ говорите 'Я не знаю'!\n"
        }
        
        data_instruction = ""
        if agent_responses:
            data_instruction = data_instructions.get(language, data_instructions["en"])

        temporal_str = await build_temporal_context() if self._needs_temporal_context(user_message, intent) else ""
        
        # Language-specific user prompt templates
        prompt_templates = {
            "tr": f"""Misafir Mesajı: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Lütfen bu bilgileri sentezleyip misafire profesyonel ve sıcak bir şekilde cevap ver.""",
            "en": f"""Guest Message: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Please synthesize this information and respond to the guest professionally and warmly.""",
            "de": f"""Gast Nachricht: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Bitte fassen Sie diese Informationen zusammen und antworten Sie dem Gast professionell und herzlich.""",
            "ru": f"""Сообщение гостя: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Пожалуйста, обобщите эту информацию и ответьте гостю профессионально и тепло."""
        }
        
        user_prompt = prompt_templates.get(language, prompt_templates["en"])
        if language not in ["tr", "en", "de", "ru"]:
            lang_name = self._get_language_name(language)
            user_prompt += f"\n\n⚠️ REMINDER: You MUST write the response in {lang_name}."
            
        messages.append({"role": "user", "content": user_prompt})

        
        # Call LLM
        response = await self._call_llm(
            messages=messages,
            temperature=0.4,  # Warm tone but factual — high temp risks drifting from DB data
            max_tokens=800
        )
        
        response_text = response["content"]
        
        # Generate suggestions based on intent
        suggestions = self._generate_suggestions(intent, language)
        
        return {
            "response": response_text,
            "suggestions": suggestions,
            "intent": intent,
        }
    
    def _generate_suggestions(self, intent: str, language: str = "tr") -> List[str]:
        """Generate follow-up suggestions based on intent, in the guest's language."""
        suggestions_map = {
            "tr": {
                "restaurant_query": [
                    "Vejetaryen seçenekler var mı?",
                    "A-la-carte restoran için rezervasyon gerekli mi?",
                    "Oda servisi menüsünü görebilir miyim?",
                ],
                "bar_query": [
                    "Barlar saat kaça kadar açık?",
                    "Alkolsüz kokteyl seçenekleri var mı?",
                ],
                "reservation_query": [
                    "Geç çıkış (late check-out) mümkün mü?",
                    "Rezervasyonuma not ekletebilir miyim?",
                ],
                "policy_question": [
                    "İptal politikanız nedir?",
                    "Check-in ve check-out saatleri nedir?",
                ],
                "facility_query": [
                    "Spa hizmetleriniz nelerdir?",
                    "Havuz saat kaça kadar açık?",
                ],
                "event_query": [
                    "Bu akşam hangi etkinlikler var?",
                    "Çocuklar için aktivite var mı?",
                ],
                "service_query": [
                    "Oda servisi 24 saat açık mı?",
                    "Çamaşır yıkama hizmetiniz var mı?",
                ],
                "kids_club_query": [
                    "Kids club hangi yaş grupları için?",
                    "Çocuk havuzu saatleri nedir?",
                ],
            },
            "en": {
                "restaurant_query": [
                    "Are there vegetarian options?",
                    "Does the a-la-carte restaurant require a reservation?",
                    "Can I see the room service menu?",
                ],
                "bar_query": [
                    "Until what time are the bars open?",
                    "Are there non-alcoholic cocktail options?",
                ],
                "reservation_query": [
                    "Is late check-out possible?",
                    "Can I add a note to my reservation?",
                ],
                "policy_question": [
                    "What is your cancellation policy?",
                    "What are the check-in and check-out times?",
                ],
                "facility_query": [
                    "What spa services do you offer?",
                    "Until what time is the pool open?",
                ],
                "event_query": [
                    "What events are on tonight?",
                    "Are there activities for kids?",
                ],
                "service_query": [
                    "Is room service available 24 hours?",
                    "Do you offer laundry service?",
                ],
                "kids_club_query": [
                    "Which age groups is the kids club for?",
                    "What are the kids pool hours?",
                ],
            },
        }
        defaults = {
            "tr": [
                "Restoran saatlerini öğrenebilir miyim?",
                "Bugün hangi etkinlikler var?",
                "Spa hizmetleriniz nelerdir?",
            ],
            "en": [
                "What are the restaurant hours?",
                "What events are on today?",
                "What spa services do you offer?",
            ],
        }
        lang_key = language if language in suggestions_map else "en"
        return suggestions_map[lang_key].get(intent, defaults[lang_key])

    async def execute_stream(self, input_data: Dict[str, Any]):
        """
        Generate final response with streaming.
        
        Args:
            input_data: {
                "user_message": str,
                "intent": str,
                "context": List[Dict],
                "agent_responses": Dict[str, Any],
                "language": str,
            }
            
        Returns:
            AsyncIterator of token chunks
        """
        user_message = input_data.get("user_message", "")
        intent = input_data.get("intent", "general_question")
        context = input_data.get("context", [])
        agent_responses = input_data.get("agent_responses", {})
        language = input_data.get("language", "tr")
        
        # Language-specific context headers
        headers = {
            "tr": {"info": "DİĞER DEPARTMANLARDAN GELEN BİLGİLER:", "history": "GEÇMİŞ KONUŞMA:", "guest": "Misafir", "you": "Sen"},
            "en": {"info": "INFORMATION FROM OTHER DEPARTMENTS:", "history": "CONVERSATION HISTORY:", "guest": "Guest", "you": "You"},
            "de": {"info": "INFORMATIONEN VON ANDEREN ABTEILUNGEN:", "history": "GESPRÄCHSVERLAUF:", "guest": "Gast", "you": "Sie"},
            "ru": {"info": "ИНФОРМАЦИЯ ОТ ДРУГИХ ОТДЕЛОВ:", "history": "ИСТОРИЯ РАЗГОВОРА:", "guest": "Гость", "you": "Вы"}
        }
        
        lang_headers = headers.get(language, headers["en"])
        
        # Build context for GRM (database rows are passed raw)
        context_str = self._build_agent_context(agent_responses, lang_headers)
        
        # Conversation history is passed via the messages array below (not duplicated in the prompt)
                
        # Build messages for LLM
        system_content = self._create_system_prompt(language) + EVIDENCE_POLICY
        if language not in ["tr", "en", "de", "ru"]:
            lang_name = self._get_language_name(language)
            system_content += f"\n\n🚨 CRITICAL LANGUAGE RULE: You MUST write the entire response and all bullet points/recommendations in {lang_name} ({language}). Do NOT respond in Turkish, English, or any other language except {lang_name}."
            
        messages = [
            {"role": "system", "content": system_content},
        ]
        
        # Add conversation history if available
        if context:
            for msg in context[-6:]:
                messages.append({"role": msg["role"], "content": msg["content"]})
        
        # Language-specific data instruction
        data_instructions = {
            "tr": "\n⚠️ ÖNEMLİ: Yukarıdaki 'DİĞER DEPARTMANLARDAN GELEN BİLGİLER' bölümünde VERİTABANINDAN çekilen GERÇEK veriler var. Bu bilgileri MUTLAKA kullanarak cevap ver. 'Bilmiyorum' DEME!\n",
            "en": "\n⚠️ IMPORTANT: The 'INFORMATION FROM OTHER DEPARTMENTS' section above contains REAL data from the DATABASE. You MUST use this information in your response. Do NOT say 'I don't know'!\n",
            "de": "\n⚠️ WICHTIG: Der Abschnitt 'INFORMATIONEN VON ANDEREN ABTEILUNGEN' oben enthält ECHTE Daten aus der DATENBANK. Sie MÜSSEN diese Informationen in Ihrer Antwort verwenden. Sagen Sie NICHT 'Ich weiß nicht'!\n",
            "ru": "\n⚠️ ВАЖНО: Раздел 'ИНФОРМАЦИЯ ОТ ДРУГИХ ОТДЕЛОВ' выше содержит РЕАЛЬНЫЕ данные из БАЗЫ ДАННЫХ. Вы ДОЛЖНЫ использовать эту информацию в своем ответе. НЕ говорите 'Я не знаю'!\n"
        }
        
        data_instruction = ""
        if agent_responses:
            data_instruction = data_instructions.get(language, data_instructions["en"])

        temporal_str = await build_temporal_context() if self._needs_temporal_context(user_message, intent) else ""
        
        # Language-specific user prompt templates
        prompt_templates = {
            "tr": f"""Misafir Mesajı: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Lütfen bu bilgileri sentezleyip misafire profesyonel ve sıcak bir şekilde cevap ver.""",
            "en": f"""Guest Message: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Please synthesize this information and respond to the guest professionally and warmly.""",
            "de": f"""Gast Nachricht: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Bitte fassen Sie diese Informationen zusammen und antworten Sie dem Gast professionell und herzlich.""",
            "ru": f"""Сообщение гостя: "{user_message}"
Intent: {intent}
{temporal_str}
{context_str}
{data_instruction}
Пожалуйста, обобщите эту информацию и ответьте гостю профессионально и тепло."""
        }
        
        user_prompt = prompt_templates.get(language, prompt_templates["en"])
        if language not in ["tr", "en", "de", "ru"]:
            lang_name = self._get_language_name(language)
            user_prompt += f"\n\n⚠️ REMINDER: You MUST write the response in {lang_name}."
            
        messages.append({"role": "user", "content": user_prompt})
        
        # Return the async generator directly
        return await openai_manager.chat_completion(
            messages=messages,
            model=self.model,
            temperature=0.4,
            max_tokens=800,
            stream=True
        )
