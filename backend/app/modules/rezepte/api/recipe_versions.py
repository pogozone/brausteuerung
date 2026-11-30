from flask import Blueprint, request
from flask.views import MethodView

from ..application.recipe_version_service import RecipeVersionService


recipe_versions_api = Blueprint("recipe_versions_api", __name__)


class RecipeVersionView(MethodView):
    def post(self, recipe_id):
        return RecipeVersionService.create(
            recipe_id,
            request.get_json(silent=True),
        )


recipe_versions_api.add_url_rule(
    "/<int:recipe_id>/versions",
    view_func=RecipeVersionView.as_view("create"),
    strict_slashes=False,
)