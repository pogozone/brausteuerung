"""Prüft die YAML-Navigation in tatsächlich gerenderten Flask-Seiten."""
import os
import unittest
import requests
from unittest.mock import patch

os.environ.setdefault('BACKEND_API_URL', 'http://127.0.0.1:9999/api/v1')

from frontend.app import create_app


class NavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.testing = True

    def test_dashboard_and_hardware_render_navigation(self):
        with self.app.test_client() as client:
            for path, section in (('/auswertungen/', 'Dashboard'),
                                  ('/hardware/erstellen/', 'Erstellen')):
                with self.subTest(path=path):
                    response = client.get(path)
                    text = response.get_data(as_text=True)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('aria-label="Hauptnavigation"', text)
                    self.assertIn('aria-label="Modulnavigation"', text)
                    self.assertIn(f'>{section}</a>', text)

    def test_recipe_success_has_all_three_navigation_levels(self):
        class Result:
            def raise_for_status(self):
                pass
            def json(self):
                return {'recipes': []}
        with patch('frontend.app.modules.rezepte.routes.requests.get', return_value=Result()):
            with self.app.test_client() as client:
                response = client.get('/rezepte/')
                text = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 200)
                for level in ('Hauptnavigation', 'Modulnavigation', 'Featurenavigation'):
                    self.assertEqual(text.count(f'aria-label="{level}"'), 1)

    @patch("requests.get", side_effect=requests.ConnectionError())
    def test_backend_failures_keep_page_navigation_and_status(self, mocked_get):
        with self.app.test_client() as client:
            for path in ('/rezepte/', '/rezepte/admin/role-system/'):
                with self.subTest(path=path):
                    response = client.get(path)
                    text = response.get_data(as_text=True)
                    self.assertEqual(response.status_code, 502)
                    for level in ('Hauptnavigation', 'Modulnavigation', 'Featurenavigation'):
                        self.assertEqual(text.count(f'aria-label="{level}"'), 1)


if __name__ == '__main__':
    unittest.main()
