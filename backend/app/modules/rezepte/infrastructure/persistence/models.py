"""Persistenzmodell des besprochenen Rezeptentwurfs.

Zutatenliste und Ablauf gehören unabhängig zur Rezeptversion.
Zugaben verbinden Schritte mit Zutaten und enthalten Teilmengen.
Composite-Fremdschlüssel verhindern Zugaben über Rezeptversionsgrenzen.
Freigabeschutz, Einheitenumrechnung und Mengenbilanz sind Service-Aufgaben.
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.database import db


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Recipe(db.Model):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(200),
        unique=True,
        nullable=False,
    )
    archived: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    versions: Mapped[list["RecipeVersion"]] = relationship(
        back_populates="recipe", order_by="RecipeVersion.version_number"
    )

    @property
    def display_name(self):
        latest = self.versions[-1] if self.versions else None
        return latest.draft.payload["name"] if latest and latest.draft else self.name

    def __repr__(self) -> str:
        return f"<Recipe {self.id}: {self.name}>"


class RecipeVersion(db.Model):
    __tablename__ = "recipe_versions"
    __table_args__ = (
        UniqueConstraint("recipe_id", "version_number", name="uq_recipe_version"),
        CheckConstraint("version_number > 0", name="ck_recipe_version_positive"),
        CheckConstraint("batch_volume_l > 0", name="ck_recipe_volume_positive"),
        CheckConstraint("mash_water_l > 0", name="ck_recipe_mash_water_positive"),
        CheckConstraint("sparge_water_l >= 0", name="ck_recipe_sparge_water_nonnegative"),
        CheckConstraint("status IN ('draft', 'released')", name="ck_recipe_version_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    beer_style: Mapped[str | None] = mapped_column(String(100))
    author_name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    batch_volume_l: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 3),
        nullable=True,
    )
    mash_water_l: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    sparge_water_l: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    target_original_extract_plato: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    target_final_extract_plato: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    target_abv_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    target_bitterness_ibu: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    target_color_ebc: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    assumed_brewhouse_efficiency_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    change_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    recipe: Mapped["Recipe"] = relationship(back_populates="versions")
    steps: Mapped[list["RecipeStep"]] = relationship(
        back_populates="recipe_version", cascade="all, delete-orphan", order_by="RecipeStep.position"
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe_version",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.position",
    )
    draft: Mapped["RecipeDraft | None"] = relationship(
        cascade="all, delete-orphan", back_populates="version"
    )

    def __repr__(self) -> str:
        return f"<RecipeVersion {self.name} v{self.version_number} recipe={self.recipe_id}>"


class RecipeDraft(db.Model):
    """Originale Formulardaten einer Version, unabhängig von deren relationaler Abbildung."""

    __tablename__ = "recipe_drafts"
    version_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_versions.id", ondelete="CASCADE"), primary_key=True
    )
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    projection_error: Mapped[str | None] = mapped_column(Text)
    version: Mapped["RecipeVersion"] = relationship(back_populates="draft")


class RecipeStep(db.Model):
    __tablename__ = "recipe_steps"
    __table_args__ = (
        UniqueConstraint("recipe_version_id", "position", name="uq_recipe_step_position"),
        UniqueConstraint("id", "recipe_version_id", name="uq_recipe_step_id_version"),
        CheckConstraint("position > 0", name="ck_recipe_step_position_positive"),
        CheckConstraint("duration_minutes IS NULL OR duration_minutes >= 0", name="ck_recipe_step_duration_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipe_version_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    step_type: Mapped[str] = mapped_column(String(30), nullable=False)
    temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    duration_minutes: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    completion_type: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    completion_note: Mapped[str | None] = mapped_column(Text)
    instructions: Mapped[str | None] = mapped_column(Text)
    recipe_version: Mapped["RecipeVersion"] = relationship(back_populates="steps")
    additions: Mapped[list["IngredientAddition"]] = relationship(
        back_populates="step",
        cascade="all, delete-orphan",
        foreign_keys="[IngredientAddition.step_id, IngredientAddition.recipe_version_id]",
        order_by="IngredientAddition.position",
    )

    def __repr__(self) -> str:
        return f"<RecipeStep {self.position}: {self.name}>"


class RecipeIngredient(db.Model):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        UniqueConstraint("recipe_version_id", "position", name="uq_recipe_ingredient_position"),
        UniqueConstraint("id", "recipe_version_id", name="uq_recipe_ingredient_id_version"),
        CheckConstraint("position > 0", name="ck_recipe_ingredient_position_positive"),
        CheckConstraint("amount > 0", name="ck_recipe_ingredient_amount_positive"),
        CheckConstraint("unit IN ('kg', 'g', 'l', 'ml', 'piece')", name="ck_recipe_ingredient_unit"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipe_version_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(nullable=False)
    ingredient_type: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(10), nullable=False)
    alpha_acid_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    recipe_version: Mapped["RecipeVersion"] = relationship(back_populates="ingredients")
    additions: Mapped[list["IngredientAddition"]] = relationship(
        back_populates="ingredient",
        cascade="all, delete-orphan",
        foreign_keys="[IngredientAddition.recipe_ingredient_id]",
    )

    def __repr__(self) -> str:
        return f"<RecipeIngredient {self.name}: {self.amount} {self.unit}>"


class IngredientAddition(db.Model):
    """Teilmenge einer Zutatenposition in einem konkreten Rezeptschritt.

    amount hat dieselbe Einheit wie ingredient.amount. Keine eigene Einheit.
    recipe_version_id wird bei Zuweisung von step durch die ORM-Beziehung
    übernommen. Bei Inserts über IDs muss es explizit mitgegeben werden.
    Beide Composite-FKs erzwingen dieselbe Rezeptversion.
    """

    __tablename__ = "ingredient_additions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["step_id", "recipe_version_id"],
            ["recipe_steps.id", "recipe_steps.recipe_version_id"],
            name="fk_addition_step_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["recipe_ingredient_id", "recipe_version_id"],
            ["recipe_ingredients.id", "recipe_ingredients.recipe_version_id"],
            name="fk_addition_ingredient_version",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("step_id", "position", name="uq_addition_step_position"),
        CheckConstraint("position > 0", name="ck_addition_position_positive"),
        CheckConstraint("amount > 0", name="ck_addition_amount_positive"),
        CheckConstraint(
            "addition_after_minutes IS NULL OR addition_after_minutes >= 0",
            name="ck_addition_time_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipe_version_id: Mapped[int] = mapped_column(nullable=False, index=True)
    step_id: Mapped[int] = mapped_column(nullable=False, index=True)
    recipe_ingredient_id: Mapped[int] = mapped_column(nullable=False, index=True)
    position: Mapped[int] = mapped_column(nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    addition_after_minutes: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    notes: Mapped[str | None] = mapped_column(Text)

    step: Mapped["RecipeStep"] = relationship(
        back_populates="additions",
        foreign_keys=[step_id, recipe_version_id],
    )
    ingredient: Mapped["RecipeIngredient"] = relationship(
        back_populates="additions",
        # Nur diese ID schreiben; recipe_version_id wird vom Schritt gesetzt.
        # Der Composite-FK prüft die gemeinsame Version in der Datenbank.
        foreign_keys=[recipe_ingredient_id],
    )

    def __repr__(self) -> str:
        return f"<IngredientAddition step={self.step_id} amount={self.amount}>"

class SystemRole(db.Model):
    __tablename__ = "recipe_system_roles"

    __table_args__ = (
        CheckConstraint(
            "(active = 1 AND active_slot IS NOT NULL AND active_slot = 1) "
            "OR (active = 0 AND active_slot IS NULL)",
            name="ck_recipe_system_role_active",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(
        String(200), unique=True, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(default=False, nullable=False)

    theme: Mapped[str | None] = mapped_column(String(24), nullable=True)

    # Internes Feld: verhindert mehrere aktive Rollen.
    active_slot: Mapped[int | None] = mapped_column(
        unique=True, nullable=True
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "content": self.content,
            "active": self.active,
            "theme": self.theme,
        }

class ArchivedChat(db.Model):
    __tablename__ = "recipe_archived_chats"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        unique=True,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    messages: Mapped[list[dict[str, str]]] = mapped_column(
        JSON,
        nullable=False,
    )

    tools_enabled: Mapped[bool] = mapped_column(
        default=False,
        server_default="0",
        nullable=False,
    )

    tool_runs: Mapped[list[dict] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    archived_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        nullable=False,
    )
class RecipeSampling(db.Model):
    """Speichert die Sampling-Werte je Rezept-KI-Aufrufart."""
    __tablename__ = "recipe_sampling"

    profile: Mapped[str] = mapped_column(String(20), primary_key=True)
    temperature: Mapped[str] = mapped_column(String(3), nullable=False)
    top_p: Mapped[str] = mapped_column(String(3), nullable=False)


class RecipeIndexJob(db.Model):
    """Hält den Indexstand einer Rezeptversion transaktional fest."""
    __tablename__ = 'recipe_index_jobs'
    version_id: Mapped[int] = mapped_column(ForeignKey('recipe_versions.id'), primary_key=True)
    revision: Mapped[int] = mapped_column(nullable=False, default=1)
    processed_revision: Mapped[int] = mapped_column(nullable=False, default=0)
