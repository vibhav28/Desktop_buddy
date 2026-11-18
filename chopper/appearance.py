"""Day/night appearance logic.

Pure functions only: no Qt, no files, no clock unless you ask for it.
That makes this the easiest module in the project to test, because you
can call it with any hour and check the answer without launching the app.
"""

from datetime import datetime

DAY = "day"
NIGHT = "night"
AUTO = "auto"

DAY_START_HOUR = 7       # 07:00 inclusive
NIGHT_START_HOUR = 19    # 19:00 inclusive


def appearance_for_hour(hour):
    """Return DAY for 07:00-18:59, NIGHT otherwise."""
    if DAY_START_HOUR <= hour < NIGHT_START_HOUR:
        return DAY
    return NIGHT


def resolve_appearance(override=AUTO, now=None):
    """Work out which appearance to show.

    override: AUTO, DAY or NIGHT. A manual choice beats the clock.
    now: a datetime, or None for the real current time. Passing one in
         is what makes this function testable.
    """
    if override in (DAY, NIGHT):
        return override
    moment = now or datetime.now()
    return appearance_for_hour(moment.hour)
