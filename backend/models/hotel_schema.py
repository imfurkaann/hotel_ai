"""
Hotel database schema - comprehensive hotel information.
"""
import uuid
from datetime import datetime, time
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey, Time, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from backend.models.database import Base


# ==================== RESTAURANT & FOOD ====================

class Restaurant(Base):
    """Restaurant/dining venues in the hotel."""
    __tablename__ = "restaurants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    cuisine_type = Column(String(50))  # 'Turkish', 'Italian', 'Asian', 'Buffet', etc.
    location = Column(String(100))  # 'Main Building', 'Beach', 'Poolside', etc.
    description = Column(Text)
    dress_code = Column(String(50))  # 'Casual', 'Smart Casual', 'Formal'
    opening_time = Column(Time)
    closing_time = Column(Time)
    reservation_required = Column(Boolean, default=False)
    capacity = Column(Integer)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    menu_items = relationship("MenuItem", back_populates="restaurant")
    
    def __repr__(self):
        return f"<Restaurant {self.name} ({self.cuisine_type})>"


class MenuItem(Base):
    """Menu items for restaurants."""
    __tablename__ = "menu_items"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    restaurant_id = Column(UUID(as_uuid=True), ForeignKey("restaurants.id"), nullable=False)
    name = Column(String(100), nullable=False)
    name_en = Column(String(100))  # English name
    category = Column(String(50))  # 'Appetizer', 'Main Course', 'Dessert', 'Beverage'
    description = Column(Text)
    price = Column(Float, default=0.0)  # 0 if included in all-inclusive
    currency = Column(String(3), default="TRY")
    is_vegetarian = Column(Boolean, default=False)
    is_vegan = Column(Boolean, default=False)
    is_gluten_free = Column(Boolean, default=False)
    allergens = Column(JSON, default=[])  # ['nuts', 'dairy', 'eggs', etc.]
    calories = Column(Integer)
    is_available = Column(Boolean, default=True)
    
    # Relationships
    restaurant = relationship("Restaurant", back_populates="menu_items")
    
    def __repr__(self):
        return f"<MenuItem {self.name} - {self.price}{self.currency}>"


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
    
    # Relationships
    activities = relationship("KidsActivity", back_populates="kids_club")
    
    def __repr__(self):
        return f"<KidsClub {self.name} ({self.age_range_min}-{self.age_range_max} years)>"


class KidsActivity(Base):
    """Activities for kids."""
    __tablename__ = "kids_activities"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kids_club_id = Column(UUID(as_uuid=True), ForeignKey("kids_clubs.id"), nullable=False)
    name = Column(String(100), nullable=False)
    activity_type = Column(String(50))  # 'Arts & Crafts', 'Sports', 'Games', 'Educational'
    description = Column(Text)
    age_range_min = Column(Integer)
    age_range_max = Column(Integer)
    duration_minutes = Column(Integer)
    days_of_week = Column(JSON, default=[])  # ['Monday', 'Tuesday', ...]
    start_time = Column(Time)
    max_participants = Column(Integer)
    requires_booking = Column(Boolean, default=False)
    is_outdoor = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    kids_club = relationship("KidsClub", back_populates="activities")
    
    def __repr__(self):
        return f"<KidsActivity {self.name} at {self.start_time}>"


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
    """Guest reservations."""
    __tablename__ = "reservations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guest_name = Column(String(100), nullable=False)
    guest_email = Column(String(100))
    guest_phone = Column(String(20))
    room_type_id = Column(UUID(as_uuid=True), ForeignKey("room_types.id"))
    room_number = Column(String(10))
    check_in_date = Column(Date, nullable=False)
    check_out_date = Column(Date, nullable=False)
    number_of_adults = Column(Integer, default=1)
    number_of_children = Column(Integer, default=0)
    package_type = Column(String(50))  # 'All Inclusive', 'Half Board', 'Room Only'
    total_price = Column(Float)
    currency = Column(String(3), default="TRY")
    status = Column(String(20), default="confirmed")  # 'confirmed', 'checked_in', 'checked_out', 'cancelled'
    special_requests = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Reservation {self.guest_name} - {self.check_in_date} to {self.check_out_date}>"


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
    """Hotel events and entertainment."""
    __tablename__ = "events"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    event_type = Column(String(50))  # 'Live Music', 'Show', 'Sports', 'Theme Night'
    description = Column(Text)
    location = Column(String(100))
    event_date = Column(Date)
    start_time = Column(Time)
    end_time = Column(Time)
    is_recurring = Column(Boolean, default=False)
    recurrence_pattern = Column(String(50))  # 'Daily', 'Weekly', 'Monday,Wednesday,Friday'
    is_free = Column(Boolean, default=True)
    price = Column(Float)
    requires_booking = Column(Boolean, default=False)
    max_participants = Column(Integer)
    age_restriction = Column(Integer)
    is_active = Column(Boolean, default=True)
    
    def __repr__(self):
        return f"<Event {self.name} on {self.event_date} at {self.start_time}>"
