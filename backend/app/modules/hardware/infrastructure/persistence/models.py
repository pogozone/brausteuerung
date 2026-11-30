"""Brauanlagen und ihre zugeordneten Komponenten."""
from backend.database import db


class BrewingSystem(db.Model):
    """Speichert eine Brauanlage als übergeordnetes Objekt."""
    __tablename__ = "brewing_systems"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    manufacturer = db.Column(db.String(200))
    model = db.Column(db.String(200))
    description = db.Column(db.Text)
    specifications = db.Column(db.JSON, nullable=False, default=dict)
    sources = db.Column(db.JSON, nullable=False, default=list)
    components = db.relationship("HardwareComponent", back_populates="system", cascade="all, delete-orphan")
    documents = db.relationship("HardwareDocument", back_populates="system", cascade="all, delete-orphan")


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
    specifications = db.Column(db.JSON, nullable=False, default=dict)
    sources = db.Column(db.JSON, nullable=False, default=list)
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
