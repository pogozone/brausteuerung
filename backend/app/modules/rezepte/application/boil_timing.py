import re
from decimal import Decimal


MINUTES = r"(?<![\d.,])(\d{1,8}(?:[.,]\d{1,2})?)\s*(?:Minuten|Min)\b\.?"
REMAINING = re.compile(
    MINUTES + r"\s+vor\s+(?:dem\s+)?(?:Kochende|Ende\s+des\s+Kochens)\b", re.I
)
BOIL_DURATION = re.compile(
    r"\b(?:Gesamtkochdauer|Gesamtkochzeit|Kochdauer|Kochzeit|"
    r"(?:Würze[- ]?)?Kochen)\s*(?:gesamt\s*)?[:=(|–—-]?\s*(?:insgesamt\s+)?" + MINUTES
    + r"(?!\.?\s+vor\b)|(?:^|[\n.!?])\s*(?:[-#]+\s*)?"
    r"(?:Würze\s+)?(?:insgesamt\s+)?" + MINUTES + r"\s+(?:lang\s+)?kochen\b",
    re.I,
)
UNRESOLVED = "Kochzeitpunkt ungeklärt."
RESOLUTION = (
    "Bitte Schrittdauer und Zugabezeitpunkt ab Schrittbeginn eintragen."
)
TIMING_RULES = (
    "duration_minutes ist die Dauer des konkreten Schritts. "
    "addition_after_minutes zählt ab Beginn genau dieses Schritts. "
    "Lege für einen zusammenhängenden Kochvorgang einen einzigen Schritt "
    "vom Typ boil mit der ausdrücklich genannten Gesamtdauer an. "
    "Ordne alle Hopfengaben diesem Schritt zu. Übernimm für jede Restkochzeit "
    "in den Zugabehinweisen (notes) die Angabe als „15 Minuten vor Kochende“ "
    "mit der jeweils genannten Minutenanzahl. Ziehe die Restkochzeit von der "
    "Gesamtdauer ab: 90 Minuten Kochen und 15 Minuten vor Ende ergeben "
    "addition_after_minutes = 75 im 90-Minuten-Schritt. "
    "Bei fehlender Kochdauer lasse duration_minutes und für solche Gaben "
    "addition_after_minutes weg. Erfinde keine Dauer und verwende die "
    "Restkochzeit nicht als Schrittdauer. Verwende Teilabschnitte nur, wenn "
    "der Rezepttext sie ausdrücklich vorgibt, mit jeweils lokalen Zeiten."
)


def minutes_from_text(pattern, text):
    return {
        Decimal(value.replace(",", "."))
        for match in pattern.finditer(text.translate(str.maketrans("", "", "*_`")))
        for value in match.groups()
        if value is not None
    }


def reconcile_boil_timing(recipe, summary):
    """Resolve unambiguous draft timings using the conversion source."""
    steps = sorted(recipe["steps"], key=lambda step: step.get("position", 0))
    boil_steps = [step for step in steps if step.get("step_type", "").lower() == "boil"]
    totals = minutes_from_text(BOIL_DURATION, summary)
    total = next(iter(totals)) if len(totals) == 1 else None
    durations = [
        Decimal(step["duration_minutes"]) if "duration_minutes" in step else None
        for step in boil_steps
    ]
    hop_positions = {
        ingredient["position"] for ingredient in recipe.get("ingredients", [])
        if ingredient.get("ingredient_type") == "hop" and "position" in ingredient
    }
    source_remaining = minutes_from_text(REMAINING, summary)
    split = (
        len(boil_steps) > 1
        and steps.index(boil_steps[-1]) - steps.index(boil_steps[0]) + 1 == len(boil_steps)
        and all(duration is not None for duration in durations)
        and sum(durations) == total
    )
    start = Decimal(0)
    for step, duration in zip(boil_steps, durations):
        hops = [
            addition for addition in step.get("additions", [])
            if addition.get("ingredient_position") in hop_positions
        ]
        instruction_times = minutes_from_text(REMAINING, step.get("instructions", ""))
        hop_times = [minutes_from_text(REMAINING, hop.get("notes", "")) for hop in hops]
        legacy_duration = (
            total is not None
            and duration is not None
            and len(boil_steps) == 1
            and len(hops) == len(step.get("additions", []))
            and {duration} in hop_times
            and all(
                "addition_after_minutes" in hop
                and remaining == {total - Decimal(hop["addition_after_minutes"])}
                for hop, remaining in zip(hops, hop_times)
            )
        )
        source_fallback = (
            len(boil_steps) == 1 and len(hops) == 1 and not instruction_times
        )
        unresolved = False
        for addition, remaining_times in zip(hops, hop_times):
            notes = addition.get("notes", "")
            if not remaining_times:
                remaining_times = source_remaining if source_fallback else instruction_times
                if len(hops) > 1 and remaining_times:
                    mark_unresolved(addition, "Restkochzeit in der Arbeitsanweisung zuordnen.")
                    unresolved = True
                    continue
                if source_fallback and remaining_times:
                    references = [
                        f"{minutes} Minuten vor Kochende" for minutes in sorted(remaining_times)
                    ]
                    addition["notes"] = "\n".join(filter(None, (notes, *references)))
            if not remaining_times:
                continue

            remaining = next(iter(remaining_times)) if len(remaining_times) == 1 else None
            after = Decimal(addition["addition_after_minutes"]) if "addition_after_minutes" in addition else None
            expected = total - remaining - start if total is not None and remaining is not None else None
            if expected is not None and expected >= 0:
                # Recognize the legacy output where a single hop's remaining
                # time was used as the duration of the entire boil.
                if (
                    len(boil_steps) == 1
                    and (duration in (None, total) or legacy_duration
                         or (len(step.get("additions", [])) == 1 and duration == remaining))
                    and after in (None, expected)
                ):
                    step["duration_minutes"] = format(total, "f")
                    duration = total
                    addition["addition_after_minutes"] = format(expected, "f")
                    continue
                if split and expected <= duration and after in (None, expected):
                    addition["addition_after_minutes"] = format(expected, "f")
                    continue
            reason = (
                "Gesamtkochdauer konnte nicht eindeutig übernommen werden."
                if total is None else "Restkochzeit, Schrittdauer und Zugabezeitpunkt bitte abgleichen."
            )
            mark_unresolved(addition, reason)
            unresolved = True
        if unresolved and len(boil_steps) == 1 and total is None:
            step.pop("duration_minutes", None)
            if step.get("completion_type") == "duration":
                step["completion_type"] = "manual"
        if split:
            start += duration


def mark_unresolved(addition, reason):
    after = addition.pop("addition_after_minutes", None)
    previous = f" KI-Vorschlag: {after} min ab Schrittbeginn." if after is not None else ""
    notes = addition.get("notes", "")
    addition["notes"] = f"{UNRESOLVED} {reason}{previous}\n{notes}".rstrip()
