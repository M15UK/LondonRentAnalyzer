"""Business rules that turn a model prediction into advice for a property manager.

The model only predicts a market price. These rules decide what that means for
the user's own price and when the advice should come with a warning. They are
kept separate from the model and the API so they can be tested on their own.
"""
from dataclasses import dataclass, field

UNDER, FAIR, OVER = "Under priced", "Fairly priced", "Over priced"
# Above this gap the inputs are more likely to be wrong than the price
LARGE_GAP_PCT = 60.0


@dataclass(frozen=True)
class BandSettings:
    lower_factor: float           # fair band starts at prediction x lower_factor
    upper_factor: float           # fair band ends at prediction x upper_factor
    min_price: float              # cheapest price seen in training
    max_price: float              # most expensive price seen in training
    cheap_limit: float            # model overestimates listings below this
    expensive_limit: float        # model underestimates listings above this


@dataclass(frozen=True)
class PriceVerdict:
    verdict: str
    predicted_price: float
    fair_low: float
    fair_high: float
    difference_pct: float
    message: str
    warnings: list = field(default_factory=list)


def judge_price(current_price, predicted_price, room_type, band):
    """Compare the user's nightly price with the model's market estimate."""
    if current_price <= 0 or predicted_price <= 0:
        raise ValueError("Prices must be positive")

    fair_low = predicted_price * band.lower_factor
    fair_high = predicted_price * band.upper_factor
    difference_pct = (current_price - predicted_price) / predicted_price * 100

    # Judge against the whole pounds the user sees, so the verdict never contradicts the message
    shown_low, shown_high = round(fair_low), round(fair_high)
    if current_price < shown_low:
        verdict = UNDER
        message = (f"Your price is below the fair range. Similar listings suggest you could "
                   f"charge between £{shown_low} and £{shown_high} a night.")
    elif current_price > shown_high:
        verdict = OVER
        message = (f"Your price is above the fair range. Similar listings sit between "
                   f"£{shown_low} and £{shown_high} a night, so you may get fewer bookings.")
    else:
        verdict = FAIR
        message = (f"Your price is within the fair range of £{shown_low} to "
                   f"£{shown_high} a night for similar listings.")

    return PriceVerdict(
        verdict=verdict,
        predicted_price=round(predicted_price, 2),
        fair_low=round(fair_low, 2),
        fair_high=round(fair_high, 2),
        difference_pct=round(difference_pct, 1),
        message=message,
        warnings=_warnings(current_price, predicted_price, room_type, difference_pct, band),
    )


def _warnings(current_price, predicted_price, room_type, difference_pct, band):
    notes = []
    if not band.min_price <= current_price <= band.max_price:
        notes.append(f"Your price is outside the £{band.min_price:.0f} to £{band.max_price:.0f} "
                     "range the model learned from, so treat this result with extra caution.")
    if room_type == "Shared room":
        notes.append("There were very few shared rooms in the data, so this estimate is less reliable.")
    # The limits are the test set's price quintiles; the prediction stands in for the true price
    if predicted_price < band.cheap_limit:
        notes.append("For the cheapest listings the model tends to estimate slightly too high, "
                     "so 'Under priced' may be overstated.")
    elif predicted_price > band.expensive_limit:
        notes.append("For the most expensive listings the model tends to estimate too low, "
                     "so 'Over priced' may be overstated.")
    if abs(difference_pct) > LARGE_GAP_PCT:
        notes.append("Your price is very far from the estimate. Please check the details you entered.")
    return notes
