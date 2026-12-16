from flask import Blueprint

from .role_system import RoleSystemView, theme_map
from .sampling import SamplingView, SamplingValuesView
from .system_messages import SystemMessagesView
from .brauknecht import BrauknechtView, ChatArchiveView, ChatRolesView, RecipeCandidatesView
from .recipe_conversion import RecipeConversionView, RecipeEditorEventView
from .recipe_edit import RecipeEditView
from .chat_list import ChatListView, ChatDetailView
from .recipe_versions import RecipeVersionsView
from .recipe_version import RecipeVersionView
from .chat_comparison import ChatComparisonView

blueprint = Blueprint(
    "rezepte",
    __name__,
    url_prefix="/rezepte",
    template_folder="templates",
    static_folder="static",
)

blueprint.add_url_rule("/designs/", view_func=theme_map)
blueprint.add_url_rule("/admin/system-messages/", view_func=SystemMessagesView.as_view("system_messages"))

blueprint.add_url_rule(
    "/admin/sampling/values/",
    view_func=SamplingValuesView.as_view("sampling_values"),
)

blueprint.add_url_rule(
    "/admin/sampling/",
    view_func=SamplingView.as_view("sampling"),
)

blueprint.add_url_rule(
    "/admin/role-system/",
    view_func=RoleSystemView.as_view("role_system"),
)

blueprint.add_url_rule(
    "/brauknecht/roles/",
    view_func=ChatRolesView.as_view("chat_roles"),
)
blueprint.add_url_rule("/brauknecht/recipes/", view_func=RecipeCandidatesView.as_view("recipe_candidates"))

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
blueprint.add_url_rule("/brauknecht/recipe/editor-event/",
                       view_func=RecipeEditorEventView.as_view("recipe_editor_event"))

blueprint.add_url_rule(
    "/develop/load/<int:recipe_id>/",
    view_func=RecipeEditView.as_view("load_recipe"),
)

blueprint.add_url_rule(
    "/chats/",
    view_func=ChatListView.as_view("chats"),
)

blueprint.add_url_rule(
    "/chats/<int:chat_id>/",
    view_func=ChatDetailView.as_view("chat_detail"),
)

blueprint.add_url_rule(
    "/<int:recipe_id>/versionen/",
    view_func=RecipeVersionsView.as_view("versions"),
)

blueprint.add_url_rule(
    "/develop/version/<int:recipe_id>/",
    view_func=RecipeVersionView.as_view("save_version"),
)

blueprint.add_url_rule(
    "/develop/vergleich/",
    view_func=ChatComparisonView.as_view("chat_comparison"),
)

from . import routes as routes

from . import rag as rag
