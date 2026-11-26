"""Konfiguration der Weboberfläche."""
import os

class Config:
    BACKEND_API_URL = os.environ.get("BACKEND_API_URL", "http://localhost:5001/api/v1")
