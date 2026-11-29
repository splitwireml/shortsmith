"""The row every model list returns, and the price words rows share (docs/15, "Model lists")."""

from collections.abc import Iterable

# The unit a user types a price to confirm in, per kind. Speech is typed a minute and
# stored a second (x/60).
CONFIRM_UNITS = {
    "text": "per_1m_tokens",
    "image": "per_image",
    "video": "per_second",
    "speech": "per_minute",
}


def row(
    model_id: str,
    name: str,
    maker: str,
    maker_name: str,
    *,
    kind: str,
    created: int | None = None,
    context: int | None = None,
    abilities: Iterable[str] = (),
    rates: dict | None = None,
    price_text: str | None = None,
    suggested: float | None = None,
    shuts_down: str | None = None,
    note: str | None = None,
) -> dict:
    """One model. Without `rates` the user confirms a price first, in the kind's unit.
    `price_text` defaults to Shortsmith's wording of `rates` (decision 11)."""
    if price_text is None:
        price_text = words(rates) if rates else ""
    return {
        "id": model_id,
        "name": name,
        "maker": maker,
        "maker_name": maker_name,
        "created": created,
        "context": context,
        "abilities": list(abilities),
        "price_text": price_text,
        "rates": rates,
        "confirm": None if rates else {"unit": CONFIRM_UNITS[kind], "suggested": suggested},
        "shuts_down": shuts_down,
        "note": note,
    }


def having(**abilities: bool) -> list[str]:
    """The names of the abilities that apply."""
    return [name for name, applies in abilities.items() if applies]


def _money(amount: float) -> str:
    """$2.00, $0.42, $0.0695: cents, or up to four places for a small price."""
    text = f"{amount:.4f}".rstrip("0")
    return f"${amount:.2f}" if len(text.partition(".")[2]) < 2 else f"${text}"


def words(rates: dict) -> str:
    """Shortsmith's wording of a price, e.g. "$2.00 in · $10.00 out per 1M tokens"."""
    if "per_second" in rates or "per_second_by_resolution" in rates:
        figures = list(rates.get("per_second_by_resolution", {}).values())
        if "per_second" in rates:
            figures.append(rates["per_second"])
        low, high = min(figures), max(figures)
        span = _money(low) if low == high else f"{_money(low)}–{_money(high)}"
        return f"{span} per second"
    if "per_image" in rates:
        return f"{_money(rates['per_image'])} per picture"
    if not any(rates.values()):
        return "Free"
    labels = (
        ("input_per_1m", "in"), ("output_per_1m", "out"), ("audio_output_per_1m", "audio out"),
    )
    parts = [f"{_money(rates[key])} {label}" for key, label in labels if key in rates]
    return " · ".join(parts) + " per 1M tokens"
