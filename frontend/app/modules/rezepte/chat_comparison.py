from flask import render_template
from flask.views import MethodView


class ChatComparisonView(MethodView):
    def get(self):
        return render_template("rezepte/chat_comparison.html")