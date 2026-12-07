"""Einzige Auswertung der KI-Provider-Konfiguration aus Umgebungsvariablen."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Endpoint:
    """Hält die Verbindungseinstellungen einer KI-Anfrage."""
    provider: str
    url: str
    api_key: str
    model: str


def value(name):
    """Liest einen Konfigurationswert ohne zwischengespeicherte Geheimnisse."""
    return os.getenv(name, '').strip()


def exchange_rate():
    """Liefert den optionalen Wechselkurs für die Verbrauchserfassung."""
    return value('AI_USD_TO_EUR')


def has_provider_key(provider):
    """Meldet, ob ein Schlüssel für diesen Anbieter eingerichtet ist."""
    return bool(value({'openrouter': 'OPEN_ROUTER_API_KEY', 'openai': 'OPENAI_API_KEY'}.get(provider, '')))


def endpoint(kind, provider=None):
    """Wählt Provider, URL, Schlüssel und Modell für Chat, Bild, Embedding oder Generation."""
    if kind not in ('chat', 'image', 'embedding', 'generation'):
        raise ValueError(f'Unbekannte KI-Aufrufart: {kind}.')
    selected = (provider or value({'image': 'AI_IMAGE_PROVIDER', 'embedding': 'AI_EMBEDDING_PROVIDER'}.get(kind, 'AI_PROVIDER'))
                or (value('AI_PROVIDER') if kind == 'image' else 'openrouter')).lower()
    if selected not in ('openrouter', 'openai'):
        raise ValueError(f'Unbekannter KI-Provider: {selected}.')
    key_name = {'openrouter': 'OPEN_ROUTER_API_KEY', 'openai': 'OPENAI_API_KEY'}[selected]
    url_name = f'AI_{selected.upper()}_{kind.upper()}_URL'
    model_name = {'chat': 'AI_MODEL', 'image': 'AI_IMAGE_MODEL', 'embedding': 'EMBEDDING_MODEL'}.get(kind)
    url, key, model = value(url_name), value(key_name), value(model_name) if model_name else ''
    if not url:
        raise ValueError(f'{url_name} fehlt in .env.')
    if not key:
        raise ValueError(f'{key_name} fehlt in .env.')
    if model_name and not model:
        raise ValueError(f'{model_name} fehlt in .env.')
    return Endpoint(selected, url, key, model)
