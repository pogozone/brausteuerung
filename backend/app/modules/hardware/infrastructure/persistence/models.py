"""Brauanlagen und ihre zugeordneten Komponenten."""
import json
from sqlalchemy.types import TypeDecorator, UnicodeText
from backend.database import db


class ReadableJSON(TypeDecorator):
    """Speichert Hardware-JSON als lesbaren UTF-8-Text statt als Datenbank-JSON."""
    impl = UnicodeText
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Schreibt Umlaute und andere Unicode-Zeichen direkt in den Text."""
        return json.dumps(value, ensure_ascii=False) if value is not None else None

    def process_result_value(self, value, dialect):
        """Liefert gespeicherte JSON-Texte wieder als Python-Werte."""
        return json.loads(value) if isinstance(value, str) else value


class BrewingSystem(db.Model):
    """Speichert eine Brauanlage als übergeordnetes Objekt."""
    __tablename__ = "brewing_systems"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    manufacturer = db.Column(db.String(200))
    model = db.Column(db.String(200))
    description = db.Column(db.Text)
    specifications = db.Column(ReadableJSON(), nullable=False, default=dict)
    sources = db.Column(ReadableJSON(), nullable=False, default=list)
    components = db.relationship("HardwareComponent", back_populates="system", cascade="all, delete-orphan")
    documents = db.relationship("HardwareDocument", back_populates="system", cascade="all, delete-orphan")
    address = db.relationship("BrewingSystemAddress", back_populates="system", uselist=False, cascade="all, delete-orphan")
    equipment_profile = db.relationship("EquipmentProfile", back_populates="system", uselist=False, cascade="all, delete-orphan")


class BrewingSystemAddress(db.Model):
    """Speichert genau eine Standortadresse je Brauanlage."""
    __tablename__ = "brewing_system_addresses"

    system_id = db.Column(db.Integer, db.ForeignKey("brewing_systems.id", ondelete="CASCADE"), primary_key=True)
    name = db.Column(db.String(200))
    street = db.Column(db.String(200))
    postal_code = db.Column(db.String(30))
    city = db.Column(db.String(200))
    country = db.Column(db.String(100))
    phone = db.Column(db.String(100))
    email = db.Column(db.String(254))
    system = db.relationship("BrewingSystem", back_populates="address")


class HardwareComponent(db.Model):
    """Speichert eine Komponente genau einer Brauanlage."""
    __tablename__ = "hardware_components"

    id = db.Column(db.Integer, primary_key=True)
    system_id = db.Column(db.Integer, db.ForeignKey("brewing_systems.id"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    kind = db.Column(db.String(100))
    manufacturer = db.Column(db.String(200))
    model = db.Column(db.String(200))
    description = db.Column(db.Text)
    specifications = db.Column(ReadableJSON(), nullable=False, default=dict)
    sources = db.Column(ReadableJSON(), nullable=False, default=list)
    system = db.relationship("BrewingSystem", back_populates="components")
    image = db.relationship("ComponentImage", back_populates="component", uselist=False, cascade="all, delete-orphan")


class HardwareDocument(db.Model):
    """Ordnet einer Brauanlage ein hochgeladenes Dokument zu."""
    __tablename__ = "hardware_documents"

    id = db.Column(db.Integer, primary_key=True)
    system_id = db.Column(db.Integer, db.ForeignKey("brewing_systems.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(30), nullable=False)
    storage_name = db.Column(db.String(40), nullable=False, unique=True)
    system = db.relationship("BrewingSystem", back_populates="documents")


class ComponentImage(db.Model):
    """Verknüpft ein Bild oder KI-Schema mit genau einer Komponente."""
    __tablename__ = "component_images"

    id = db.Column(db.Integer, primary_key=True)
    component_id = db.Column(db.Integer, db.ForeignKey("hardware_components.id"), unique=True, nullable=False)
    storage_name = db.Column(db.String(40), nullable=False, unique=True)
    origin = db.Column(db.String(30), nullable=False)
    source = db.Column(db.String(255))
    component = db.relationship("HardwareComponent", back_populates="image")


class EquipmentProfile(db.Model):
    """Hält gemessene Volumen und Verluste einer Brauanlage fest."""
    __tablename__ = "equipment_profiles"
    system_id = db.Column(db.Integer, db.ForeignKey("brewing_systems.id", ondelete="CASCADE"), primary_key=True)
    efficiency_percent = db.Column(db.Numeric(5, 2))
    max_mash_l = db.Column(db.Numeric(10, 3))
    max_kettle_l = db.Column(db.Numeric(10, 3))
    max_brewing_water_l = db.Column(db.Numeric(10, 3))
    boiloff_l_per_hour = db.Column(db.Numeric(10, 3))
    trub_loss_l = db.Column(db.Numeric(10, 3))
    mash_loss_l = db.Column(db.Numeric(10, 3))
    system = db.relationship("BrewingSystem", back_populates="equipment_profile")


class HardwareIndexJob(db.Model):
    """Hält den Indexstand einer Brauanlage transaktional fest."""
    __tablename__ = "hardware_index_jobs"
    system_id = db.Column(db.Integer, primary_key=True)
    revision = db.Column(db.Integer, nullable=False, default=1)
    processed_revision = db.Column(db.Integer, nullable=False, default=0)
