"""
Hotel database schema - comprehensive hotel information.
"""
import uuid
from datetime import datetime, time
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey, Time, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, synonym
from backend.models.database import Base


# ==================== RESTAURANT & FOOD ====================

class Restaurant(Base):
    """Restaurant/dining venues in the hotel (mapped to Drizzle schema)."""
    __tablename__ = "restaurants"
    
    id = Column(String, primary_key=True)
    name = Column(String(100), nullable=False)
    cuisine = Column(String(50))  # 'Turkish', 'Italian', 'Asian', 'Buffet', etc.
    cuisine_type = synonym("cuisine")
    location = Column(String(100))  # 'Main Building', 'Beach', 'Poolside', etc.
    description = Column(Text)
    dress_code = Column(String(50))  # 'Casual', 'Smart Casual', 'Formal'
    open_time = Column(Time)
    opening_time = synonym("open_time")
    close_time = Column(Time)
    closing_time = synonym("close_time")
    reservation = Column(Boolean, default=False)
    reservation_required = synonym("reservation")
    capacity = Column(Integer)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    menu_items = relationship("MenuItem", back_populates="restaurant")
    
    def __repr__(self):
        return f"<Restaurant {self.name} ({self.cuisine})>"


class MenuItem(Base):
    """Menu items for restaurants (mapped to Drizzle schema)."""
    __tablename__ = "menu_items"
    
    id = Column(String, primary_key=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    price = Column(Float, default=0.0)
    is_vegetarian = Column(Boolean, default=False)
    allergens = Column(Text, default='[]')
    category = Column(String(50))
    
    # Dummy properties for backward compatibility
    @property
    def name_en(self):
        return self.name
    @property
    def currency(self):
        return "TRY"
    @property
    def is_vegan(self):
        return False
    @property
    def is_gluten_free(self):
        return False
    @property
    def calories(self):
        return None
    @property
    def is_available(self):
        return True
    
    # Relationships
    restaurant = relationship("Restaurant", back_populates="menu_items")
    
    def __repr__(self):
        return f"<MenuItem {self.name} - {self.price}>"


# ==================== BARS & BEVERAGES ====================

class Bar(Base):
    """Bars in the hotel."""
    __tablename__ = "bars"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    bar_type = Column(String(50))  # 'Pool Bar', 'Beach Bar', 'Lobby Bar', 'Disco Bar'
    location = Column(String(100))
    description = Column(Text)
    opening_time = Column(Time)
    closing_time = Column(Time)
    is_24_hours = Column(Boolean, default=False)
    age_restriction = Column(Integer, default=0)  # 18+ for alcohol bars
    is_active = Column(Boolean, default=True)
    
    # Relationships
    beverages = relationship("Beverage", back_populates="bar")
    
    def __repr__(self):
        return f"<Bar {self.name} ({self.location})>"


class Beverage(Base):
    """Beverages available at bars."""
    __tablename__ = "beverages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bar_id = Column(UUID(as_uuid=True), ForeignKey("bars.id"), nullable=False)
    name = Column(String(100), nullable=False)
    beverage_type = Column(String(50))  # 'Alcoholic', 'Non-Alcoholic', 'Hot', 'Soft Drink'
    category = Column(String(50))  # 'Beer', 'Wine', 'Cocktail', 'Juice', 'Coffee', etc.
    brand = Column(String(100))
    description = Column(Text)
    price = Column(Float, default=0.0)
    currency = Column(String(3), default="TRY")
    alcohol_content = Column(Float)  # Percentage
    size_ml = Column(Integer)  # Size in milliliters
    is_included_in_package = Column(Boolean, default=True)  # All-inclusive or extra
    is_available = Column(Boolean, default=True)
    
    # Relationships
    bar = relationship("Bar", back_populates="beverages")
    
    def __repr__(self):
        return f"<Beverage {self.name} ({self.beverage_type})>"


# ==================== KIDS CLUB & ACTIVITIES ====================

class KidsClub(Base):
    """Kids club facilities."""
    __tablename__ = "kids_clubs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    age_range_min = Column(Integer)  # Minimum age
    age_range_max = Column(Integer)  # Maximum age
    location = Column(String(100))
    description = Column(Text)
    opening_time = Column(Time)
    closing_time = Column(Time)
    capacity = Column(Integer)
    supervision_ratio = Column(String(20))  # '1:10' (1 staff per 10 kids)
    is_active = Column(Boolean, default=True)
    
    # Relationships (disabled since kids_activities schema was updated)
    @property
    def activities(self):
        return []
    
    def __repr__(self):
        return f"<KidsClub {self.name} ({self.age_range_min}-{self.age_range_max} years)>"


class KidsActivity(Base):
    """Activities for kids."""
    __tablename__ = "kids_activities"
    
    id = Column(Integer, primary_key=True)
    day = Column(String(20))
    time = Column(String(10))
    event = Column(String(100), nullable=False)
    order_index = Column(Integer)
    service_id = Column(String, ForeignKey("kids_services.id"))
    
    # Relationships
    service = relationship("KidsService", back_populates="activities")
    
    # Backwards compatibility properties
    @property
    def name(self):
        return self.event
        
    @property
    def start_time(self):
        if not self.time:
            return None
        try:
            h, m = map(int, self.time.split(':'))
            return time(h, m)
        except Exception:
            return None
            
    @property
    def activity_type(self):
        return "General"
        
    @property
    def description(self):
        return ""
        
    @property
    def age_range_min(self):
        return 4
        
    @property
    def age_range_max(self):
        return 12
        
    @property
    def duration_minutes(self):
        return 60
        
    @property
    def days_of_week(self):
        return [self.day] if self.day else []
        
    @property
    def max_participants(self):
        return 20
        
    @property
    def requires_booking(self):
        return False
        
    @property
    def is_outdoor(self):
        return False
        
    @property
    def is_active(self):
        return True
    
    def __repr__(self):
        return f"<KidsActivity {self.event} at {self.time}>"


# ==================== HOTEL FACILITIES & LOCATIONS ====================

class Facility(Base):
    """Hotel facilities and amenities."""
    __tablename__ = "facilities"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    facility_type = Column(String(50))  # 'Pool', 'Spa', 'Gym', 'Beach', 'Conference Room'
    location = Column(String(100))
    description = Column(Text)
    opening_time = Column(Time)
    closing_time = Column(Time)
    is_24_hours = Column(Boolean, default=False)
    requires_booking = Column(Boolean, default=False)
    capacity = Column(Integer)
    is_free = Column(Boolean, default=True)
    price = Column(Float)
    currency = Column(String(3), default="TRY")
    age_restriction = Column(Integer)
    is_active = Column(Boolean, default=True)
    
    def __repr__(self):
        return f"<Facility {self.name} ({self.facility_type})>"


class Location(Base):
    """Locations within the hotel."""
    __tablename__ = "locations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    location_type = Column(String(50))  # 'Building', 'Floor', 'Area', 'Room'
    parent_location_id = Column(UUID(as_uuid=True), ForeignKey("locations.id"))  # For hierarchy
    description = Column(Text)
    directions = Column(Text)  # How to get there
    is_accessible = Column(Boolean, default=True)  # Wheelchair accessible
    
    def __repr__(self):
        return f"<Location {self.name} ({self.location_type})>"


# ==================== ROOM TYPES & AMENITIES ====================

class RoomType(Base):
    """Room types available in the hotel."""
    __tablename__ = "room_types"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    size_sqm = Column(Integer)  # Size in square meters
    max_occupancy = Column(Integer)
    bed_type = Column(String(50))  # 'King', 'Queen', 'Twin', etc.
    view_type = Column(String(50))  # 'Sea View', 'Garden View', 'Pool View'
    floor = Column(Integer)
    base_price = Column(Float)
    currency = Column(String(3), default="TRY")
    amenities = Column(JSON, default=[])  # ['WiFi', 'Minibar', 'Balcony', etc.]
    is_available = Column(Boolean, default=True)
    
    def __repr__(self):
        return f"<RoomType {self.name} ({self.view_type})>"


# ==================== RESERVATIONS ====================

class Reservation(Base):
    """Guest reservations (mapped to Drizzle schema)."""
    __tablename__ = "reservations"
    
    id = Column(Integer, primary_key=True)
    reservation_code = Column(String(50), unique=True, nullable=False)
    room_number = Column(String(10))
    surname = Column(String(100), nullable=False)
    guest_name = Column(String(100), nullable=False)
    room_type = Column(String(100), nullable=False)
    board_type = Column(String(50), nullable=False)
    status = Column(String(20), default="confirmed")
    check_in = Column(String(20), nullable=False)
    check_in_date = synonym("check_in")
    check_out = Column(String(20), nullable=False)
    check_out_date = synonym("check_out")
    adults = Column(Integer, default=1)
    number_of_adults = synonym("adults")
    children = Column(Integer, default=0)
    number_of_children = synonym("children")
    floor = Column(Integer)
    view = Column(String(50))
    bed_type = Column(String(50))
    email = Column(String(100))
    phone = Column(String(20))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Dummy properties for backwards compatibility
    @property
    def package_type(self):
        return self.board_type
    @property
    def total_price(self):
        return 0.0
    @property
    def currency(self):
        return "TRY"
    @property
    def special_requests(self):
        return self.notes
        
    def __repr__(self):
        return f"<Reservation {self.guest_name} - {self.check_in} to {self.check_out}>"


# ==================== SERVICES & PRICES ====================

class Service(Base):
    """Additional services offered by the hotel."""
    __tablename__ = "services"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    service_type = Column(String(50))  # 'Spa', 'Transportation', 'Laundry', 'Room Service'
    description = Column(Text)
    price = Column(Float)
    currency = Column(String(3), default="TRY")
    duration_minutes = Column(Integer)
    requires_booking = Column(Boolean, default=True)
    advance_booking_hours = Column(Integer, default=24)
    is_available = Column(Boolean, default=True)
    
    def __repr__(self):
        return f"<Service {self.name} - {self.price}{self.currency}>"


# ==================== EVENTS & ENTERTAINMENT ====================

class Event(Base):
    """Hotel events and entertainment (mapped to Drizzle schema)."""
    __tablename__ = "events"
    
    id = Column(String, primary_key=True)
    title = Column(String(100), nullable=False)
    name = synonym("title")
    description = Column(Text)
    location = Column(String(100))
    date = Column(String(50))
    event_date = synonym("date")
    start_time = Column(String(20))
    end_time = Column(String(20))
    category = Column(String(50))
    color = Column(String(20))
    
    # Dummy properties for backwards compatibility
    @property
    def event_type(self):
        return self.category
    @property
    def is_recurring(self):
        return False
    @property
    def recurrence_pattern(self):
        return None
    @property
    def is_free(self):
        return True
    @property
    def price(self):
        return 0.0
    @property
    def requires_booking(self):
        return False
    @property
    def max_participants(self):
        return None
    @property
    def age_restriction(self):
        return None
    @property
    def is_active(self):
        return True
        
    def __repr__(self):
        return f"<Event {self.title} on {self.date}>"


# ==================== NEW SCHEMAS FOR POSTGRES ADAPTATION ====================

class KidsService(Base):
    """Kids service/club categories in the new database schema."""
    __tablename__ = "kids_services"
    
    id = Column(String, primary_key=True)
    title = Column(String(100), nullable=False)
    description = Column(Text)
    image = Column(String(255))
    image_alt = Column(String(255))
    order_index = Column(Integer)
    
    # Relationship to new KidsActivity
    activities = relationship("KidsActivity", back_populates="service")
    
    # Backwards compatibility properties to act as KidsClub
    @property
    def name(self):
        return self.title
    @property
    def age_range_min(self):
        return 4
    @property
    def age_range_max(self):
        return 12
    @property
    def location(self):
        return "Kids Club Area"
    @property
    def opening_time(self):
        return time(10, 0)
    @property
    def closing_time(self):
        return time(18, 0)
    @property
    def capacity(self):
        return 50
    @property
    def supervision_ratio(self):
        return "1:10"
    @property
    def is_active(self):
        return True
        
    def __repr__(self):
        return f"<KidsService {self.title}>"


class KidsServiceItem(Base):
    """Kids service items containing operating hours, age groups, etc."""
    __tablename__ = "kids_service_items"
    
    id = Column(String, primary_key=True)
    service_id = Column(String, ForeignKey("kids_services.id"), nullable=False)
    trigger = Column(String(100))
    content = Column(Text)
    order_index = Column(Integer)
    
    def __repr__(self):
        return f"<KidsServiceItem {self.id} for {self.service_id}>"


class HotelInfo(Base):
    """Hotel contact information and policies."""
    __tablename__ = "hotel_info"
    
    id = Column(Integer, primary_key=True)
    phone = Column(String(50))
    email = Column(String(100))
    whatsapp = Column(String(50))
    wifi_name = Column(String(100))
    wifi_password = Column(String(100))
    check_in_start = Column(String(20))
    check_in_end = Column(String(20))
    check_out = Column(String(20))
    cancellation_policy = Column(Text)
    about_text = Column(Text)
    
    def __repr__(self):
        return f"<HotelInfo {self.email}>"


class BeachPoolsInfo(Base):
    """Information about beach and pools."""
    __tablename__ = "beach_pools_info"
    
    id = Column(Integer, primary_key=True)
    beach_description = Column(Text)
    beach_notes = Column(Text)
    main_pool_description = Column(Text)
    indoor_pool_description = Column(Text)
    kids_pool_description = Column(Text)
    general_notes = Column(Text)
    beach_open_time = Column(Time)
    beach_close_time = Column(Time)
    main_pool_open_time = Column(Time)
    main_pool_close_time = Column(Time)
    indoor_pool_open_time = Column(Time)
    indoor_pool_close_time = Column(Time)
    kids_pool_open_time = Column(Time)
    kids_pool_close_time = Column(Time)
    
    def __repr__(self):
        return f"<BeachPoolsInfo {self.id}>"


class WellnessService(Base):
    """Wellness and Spa facilities."""
    __tablename__ = "wellness_services"
    
    id = Column(String, primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    image = Column(String(255))
    image_alt = Column(String(255))
    is_paid = Column(Boolean, default=False)
    requires_reservation = Column(Boolean, default=False)
    order_index = Column(Integer)
    open_time = Column(Time)
    close_time = Column(Time)
    
    def __repr__(self):
        return f"<WellnessService {self.name}>"


class SpaService(Base):
    """Spa specific massage and therapy treatments."""
    __tablename__ = "spa_services"
    
    id = Column(String, primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    image = Column(String(255))
    image_alt = Column(String(255))
    is_free = Column(Boolean, default=True)
    price = Column(String(50))
    requires_reservation = Column(Boolean, default=True)
    tags = Column(Text)
    order_index = Column(Integer)
    open_time = Column(Time)
    close_time = Column(Time)
    
    def __repr__(self):
        return f"<SpaService {self.name}>"


class RoomServiceItem(Base):
    """Room service food/drink items."""
    __tablename__ = "room_service_items"
    
    id = Column(String, primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    price = Column(Float, default=0.0)
    category = Column(String(50))  # 'food', 'beverage'
    allergens = Column(Text, default='[]')
    
    def __repr__(self):
        return f"<RoomServiceItem {self.name}>"

