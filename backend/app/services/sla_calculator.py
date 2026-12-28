from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo


def calculate_sla_deadline(
    started_at: datetime,
    duration_minutes: int,
    timezone_name: str,
    working_hours: dict[int, tuple[time, time]],
    holidays: set[date] | None = None
) -> datetime:
    """
    Calculate an SLA deadline using team working hours.

    Weekday mapping:
        Monday = 1
        Sunday = 7

    Time outside configured working hours,
    weekends and holidays is excluded.
    """

    if duration_minutes <= 0:
        raise ValueError("SLA duration must be positive.")

    if not working_hours:
        raise ValueError("Working hours configuration is empty.")

    holidays = holidays or set()

    timezone = ZoneInfo(timezone_name)

    if started_at.tzinfo is None:
        raise ValueError("started_at must be timezone-aware.")

    current = started_at.astimezone(timezone)

    remaining = timedelta(minutes=duration_minutes)

    while remaining > timedelta(0):

        weekday = current.isoweekday()

        # Skip weekends or days without working hours.
        if weekday not in working_hours:
            current = datetime.combine(
                current.date() + timedelta(days=1),
                time.min,
                tzinfo=timezone
            )
            continue

        # Skip configured holidays.
        if current.date() in holidays:
            current = datetime.combine(
                current.date() + timedelta(days=1),
                time.min,
                tzinfo=timezone
            )
            continue

        start_time, end_time = working_hours[weekday]

        working_start = datetime.combine(
            current.date(),
            start_time,
            tzinfo=timezone
        )

        working_end = datetime.combine(
            current.date(),
            end_time,
            tzinfo=timezone
        )

        # If before working hours, move to opening time.
        if current < working_start:
            current = working_start

        # If after working hours, move to next day.
        if current >= working_end:
            current = datetime.combine(
                current.date() + timedelta(days=1),
                time.min,
                tzinfo=timezone
            )
            continue

        # Calculate available working time today.
        available = working_end - current

        if remaining <= available:
            current = current + remaining
            remaining = timedelta(0)

        else:
            remaining -= available

            current = datetime.combine(
                current.date() + timedelta(days=1),
                time.min,
                tzinfo=timezone
            )

    return current