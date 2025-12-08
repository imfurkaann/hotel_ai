"""
Document sync strategy - Generate documents from database for RAG.
"""

# ============================================================
# VERİ AYIRMA STRATEJİSİ
# ============================================================

"""
DATABASE (Structured) - SQL Queries
=====================================
✅ KULLAN:
- Fiyatlar (dinamik, değişebilir)
- Saatler (opening_time, closing_time)
- Kapasite ve müsaitlik (is_available, capacity)
- Rezervasyonlar (check_in, check_out, status)
- Filtreleme sorguları (hangi barda, kaç kişilik, fiyat aralığı)
- İstatistikler (count, sum, avg)

ÖRNEK SORULAR:
- "Beach bar'da hangi içecekler var?"
- "Kids club saat kaçta açılıyor?"
- "15 Aralık rezervasyonum var mı?"
- "Deniz manzaralı oda fiyatı ne kadar?"
- "Spa randevusu müsait mi?"

---

DOCUMENTS (Unstructured) - RAG/Semantic Search
===============================================
✅ KULLAN:
- Politikalar (iptal, check-in/out kuralları)
- Prosedürler (nasıl yapılır, adım adım)
- Açıklamalar (otel hikayesi, felsefe)
- FAQ (sıkça sorulan sorular)
- Özel durumlar ve istisnalar
- Tanıtım metinleri

ÖRNEK SORULAR:
- "İptal politikanız nedir?"
- "Erken check-in yapabilir miyim?"
- "Evcil hayvan getirebilir miyim?"
- "All-inclusive paket neler içerir?"
- "Havuz kullanım kuralları neler?"

---

HİBRİT (Database + Document)
=============================
✅ İKİSİNİ BİRLİKTE KULLAN:
- Genel tanıtım + güncel bilgi
- Hikaye anlatımı + spesifik detay
- Politika açıklaması + fiyat bilgisi

ÖRNEK SORULAR:
- "Spa merkeziniz hakkında bilgi verir misiniz?" 
  → Document: Tanıtım metni
  → Database: Açılış saati, fiyatlar, müsaitlik

- "A la carte restoranlarınız neler?"
  → Database: Liste, saatler, rezervasyon durumu
  → Document: Mutfak felsefesi, özel tarifler
"""

# ============================================================
# DOCUMENT YAPISI
# ============================================================

DOCUMENT_CATEGORIES = {
    "hotel_policy": {
        "description": "Otel politikaları ve kurallar",
        "examples": [
            "check_in_policy",
            "check_out_policy", 
            "cancellation_policy",
            "pet_policy",
            "smoking_policy",
            "child_policy"
        ],
        "metadata_fields": ["policy_type", "last_updated", "version"]
    },
    
    "facility_description": {
        "description": "Tesis tanıtımları ve hikayeler",
        "examples": [
            "spa_philosophy",
            "restaurant_story",
            "kids_club_approach",
            "beach_experience"
        ],
        "metadata_fields": ["facility_id", "facility_type", "language"],
        "cross_reference": "facilities, restaurants, bars"
    },
    
    "faq": {
        "description": "Sıkça sorulan sorular",
        "examples": [
            "wifi_access",
            "parking_info",
            "payment_methods",
            "dress_code_info"
        ],
        "metadata_fields": ["question_category", "priority"]
    },
    
    "procedure": {
        "description": "Prosedürler ve nasıl yapılır",
        "examples": [
            "how_to_book_spa",
            "how_to_reserve_restaurant",
            "how_to_request_service",
            "emergency_procedures"
        ],
        "metadata_fields": ["procedure_type", "steps_count"]
    },
    
    "package_info": {
        "description": "Paket detayları ve kapsamları",
        "examples": [
            "all_inclusive_details",
            "ultra_all_inclusive_details",
            "honeymoon_package",
            "family_package"
        ],
        "metadata_fields": ["package_name", "inclusions", "exclusions"]
    }
}

# ============================================================
# REFERANS SİSTEMİ
# ============================================================

"""
Document'lerde database referansları:

{
    "id": "uuid-doc-123",
    "content": "Spa merkezimiz 1000m² alanda hizmet vermektedir...",
    "category": "facility_description",
    "metadata": {
        "facility_id": "uuid-facility-456",  // DB'deki Facility ID
        "facility_type": "Spa",
        "reference_type": "facility",
        "language": "tr",
        "last_synced": "2024-12-08T10:00:00Z",
        
        // Kontrol için database değerleri (opsiyonel)
        "db_snapshot": {
            "opening_time": "10:00",
            "closing_time": "20:00",
            "base_price": 100
        }
    }
}

Avantajlar:
✅ Document Agent cevap verirken DB'ye referans verebilir
✅ GRM Agent ikisini birleştirerek zengin cevap oluşturabilir
✅ Sync kontrolü yapılabilir (DB güncel mi?)
✅ Audit trail (hangi document hangi DB kaydıyla ilişkili)
"""

# ============================================================
# AGENT KARAR AĞACI
# ============================================================

ROUTING_LOGIC = """
Router Agent'ın karar mantığı:

1. SADECE DATABASE:
   - Soruda sayısal değer var mı? (fiyat, saat, kapasite)
   - Filtreleme/listeleme isteniyor mu? (hangi, kaç, nerede)
   - Durum sorgusu mu? (var mı, müsait mi, açık mı)
   
   Route: ["db", "grm"]

2. SADECE DOCUMENT:
   - Politika/kural sorusu mu? (nasıl, gerekli mi, izin var mı)
   - Açıklama isteniyor mu? (hakkında bilgi, nedir, nasıl yapılır)
   - FAQ tipi soru mu? (wifi, otopark, ödeme)
   
   Route: ["document", "grm"]

3. HİBRİT (Her ikisi):
   - Genel tanıtım + spesifik detay
   - "Spa merkeziniz hakkında bilgi" → Document (tanıtım) + DB (saat, fiyat)
   - "Restoranlarınızı tanıtır mısınız?" → DB (liste) + Document (hikaye)
   
   Route: ["db", "document", "grm"]
"""

# ============================================================
# SYNC STRATEJİLERİ
# ============================================================

AUTO_SYNC_STRATEGIES = {
    "facility_descriptions": {
        "trigger": "Facility created/updated in DB",
        "action": "Generate/update document with facility description",
        "template": """
        {facility_name} - {facility_type}
        
        {description}
        
        📍 Konum: {location}
        🕐 Açılış Saatleri: {opening_time} - {closing_time}
        💰 Ücret: {price_info}
        📝 Rezervasyon: {booking_info}
        
        [Detaylı bilgi ve güncel saatler için lütfen danışın.]
        """,
        "metadata": {
            "facility_id": "from_db",
            "sync_type": "auto",
            "version": "1.0"
        }
    },
    
    "restaurant_menus": {
        "trigger": "Manual sync or scheduled daily",
        "action": "Generate menu description from MenuItems",
        "note": "Database'de detaylı menü var, document'te sadece hikaye/felsefe"
    }
}

# ============================================================
# ÇAKIŞMA ÖNLEME KURALLARI
# ============================================================

CONFLICT_PREVENTION = """
1. SINGLE SOURCE OF TRUTH:
   - Fiyatlar: Sadece DATABASE
   - Saatler: Sadece DATABASE
   - Kapasite: Sadece DATABASE
   - Politikalar: Sadece DOCUMENT
   - Açıklamalar: Sadece DOCUMENT

2. DOCUMENT'TE REFERANS VER:
   ❌ YANLIŞ: "Spa masajımız 200 TL'dir."
   ✅ DOĞRU: "Spa masajlarımız için güncel fiyatlar değişkenlik gösterebilir."
   
   ❌ YANLIŞ: "Kids club 10:00-17:00 açıktır."
   ✅ DOĞRU: "Kids club sabah saatlerinden akşama kadar açıktır. Güncel saatler için lütfen danışın."

3. TIMESTAMP KONTROLÜ:
   - Document'te last_synced bilgisi tut
   - DB güncellendiğinde document'i flag'le
   - Agent cevap verirken sync durumunu kontrol et

4. VERSION CONTROL:
   - Her document'te version number
   - DB schema değişirse documents re-generate
   - Migration script'leri ile senkronizasyon
"""

# ============================================================
# ÖNLEM: DOCUMENT TEMPLATE'LERİ
# ============================================================

DOCUMENT_TEMPLATES = {
    "spa_description": """
    **{spa_name}**
    
    {rich_description_from_content_team}
    
    **Hizmetlerimiz:**
    {list_of_services_with_descriptions}
    
    **Felsefemiz:**
    {philosophy_and_approach}
    
    **Not:** Güncel fiyatlar, saatler ve müsaitlik bilgisi için lütfen resepsiyondan bilgi alınız.
    
    [Metadata: facility_id={id}, type=spa, sync_needed=false]
    """,
    
    "cancellation_policy": """
    **İptal ve Değişiklik Politikası**
    
    {detailed_cancellation_terms}
    
    **Önemli Notlar:**
    {special_conditions}
    
    **İletişim:**
    {contact_info}
    
    [Metadata: policy_type=cancellation, version=2.1, effective_date=2024-01-01]
    """
}

# ============================================================
# SONUÇ: BEST PRACTICE
# ============================================================

"""
✅ DATABASE: Facts (sayılar, durumlar, ilişkiler)
✅ DOCUMENTS: Context (hikayeler, politikalar, prosedürler)
✅ REFERENCE: Her document DB'ye bağlanabilir ama duplicate etmez
✅ SYNC: Otomatik sync + manual review
✅ PRIORITY: Agent routing'de hangi kaynağın öncelikli olduğunu belirt

AVANTAJLAR:
1. ✅ Tek bir truth source (fiyat, saat, kapasite)
2. ✅ Zengin context (hikaye, açıklama, politika)
3. ✅ Esneklik (DB değişse document etkilenmez)
4. ✅ Audit trail (her document nereden geldi?)
5. ✅ Maliyet optimizasyonu (DB query ucuz, RAG sadece gerektiğinde)

KÖTÜSİ (Anti-pattern):
❌ Aynı bilgiyi hem DB hem Document'te tutmak
❌ Document'te güncel fiyat yazmak
❌ DB'de long text açıklamalar (description alanları hariç)
❌ Referans sistemi olmadan duplicate data
"""
