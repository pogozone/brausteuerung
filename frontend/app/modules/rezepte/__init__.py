from flask import Blueprint

from .role_system import RoleSystemView
from .brauknecht import BrauknechtView, ChatArchiveView
from .recipe_conversion import RecipeConversionView

blueprint = Blueprint(
    "rezepte",
    __name__,
    url_prefix="/rezepte",
    template_folder="templates",
    static_folder="static",
)

blueprint.add_url_rule(
    "/admin/role-system/",
    view_func=RoleSystemView.as_view("role_system"),
)

blueprint.add_url_rule(
    "/brauknecht/",
    view_func=BrauknechtView.as_view("brauknecht"),
)

blueprint.add_url_rule(
    "/brauknecht/archive/",
    view_func=ChatArchiveView.as_view("chat_archive"),
)

blueprint.add_url_rule(
    "/brauknecht/recipe/",
    view_func=RecipeConversionView.as_view("recipe_conversion"),
)

from . import routes
