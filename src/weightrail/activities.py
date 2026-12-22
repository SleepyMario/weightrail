import math

SPORTS_STATUS = "OBS Controller GPS integration pending"


def parse_drinks(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise ValueError("Enter a number of drinks of zero or more, such as 0 or 1.5.")
    return value


def format_drinks(value: float) -> str:
    number = str(int(value)) if value.is_integer() else str(value)
    return f"{number} drink" if value == 1 else f"{number} drinks"


def parse_details(volume, abv):
    if not volume and not abv:
        return None, None
    try:
        ml = float(volume or "")
        percent = float(abv or "")
        if math.isfinite(ml) and ml > 0 and 0 <= percent <= 100:
            return ml, percent
    except ValueError:
        pass
    raise ValueError("Enter mL per drink above zero and ABV from 0 to 100%, or leave both empty.")


def intake_text(count, ml, abv):
    text = format_drinks(float(count))
    if ml is None:
        return text
    pure = count * ml * abv / 100
    return (f"{text} × {ml:g} mL at {abv:g}% ABV"
            f" · Pure alcohol {pure:.2f} mL (≈ {pure * 0.789:.1f} g)")
