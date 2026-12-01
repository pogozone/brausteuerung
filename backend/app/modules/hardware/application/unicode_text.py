"""Wandelt wörtlich gespeicherte Unicode-Escapes in lesbaren Text um."""
import re

ESCAPE = re.compile(r"\\+u([0-9a-fA-F]{4})")


def readable(value):
    """Korrigiert auch mehrfach maskierte Nicht-ASCII-Escapes rekursiv."""
    if isinstance(value, str):
        return ESCAPE.sub(lambda match: chr(int(match[1], 16))
                          if int(match[1], 16) >= 128 and not 0xD800 <= int(match[1], 16) <= 0xDFFF
                          else match[0], value)
    if isinstance(value, list):
        return [readable(item) for item in value]
    if isinstance(value, dict):
        return {readable(key): readable(item) for key, item in value.items()}
    return value
