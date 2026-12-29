"""Configuration-derived slot feasibility, without conversation interpretation."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


class SchedulingPolicy:
    def __init__(self, config, now):
        self.config = config
        self.rules = config["scheduling"]
        self.zone = ZoneInfo(config["business"]["timezone"])
        self.now = now.astimezone(self.zone)
        self.services = {service["id"]: service for service in config["services"]}

    def hours(self, day):
        intervals = self.rules["weekly_hours"][day.strftime("%A").lower()]
        for exception in self.rules["date_exceptions"]:
            if exception["date"] == day.isoformat():
                intervals = exception["hours"]
        result = []
        for opening, closing in intervals:
            if result and result[-1][1] == opening:
                result[-1] = (result[-1][0], closing)
            else:
                result.append((opening, closing))
        return result

    def proposal(self, slots, customer_id="NEW"):
        start = datetime.fromisoformat(slots["selected_start"]).astimezone(self.zone)
        variant = self.services[slots["service_id"]]["variants"][slots["vehicle_category"]]
        # Elapsed service minutes, rather than wall-clock arithmetic across DST.
        end = (start.astimezone(UTC) + timedelta(minutes=variant["service_minutes"])).astimezone(
            self.zone
        )
        occupied = (
            end.astimezone(UTC) + timedelta(minutes=self.rules["cleanup_buffer_minutes"])
        ).astimezone(self.zone)
        return {
            "customer_id": customer_id,
            "name": slots["name"],
            "phone": slots["callback_phone"],
            "service_id": slots["service_id"],
            "vehicle_category": slots["vehicle_category"],
            "condition": slots["condition"],
            "price_cents": variant["price_cents"],
            "start": start.isoformat(),
            "service_end": end.isoformat(),
            "occupied_until": occupied.isoformat(),
        }

    def rejection(self, proposal):
        start = datetime.fromisoformat(proposal["start"]).astimezone(self.zone)
        end = datetime.fromisoformat(proposal["occupied_until"]).astimezone(self.zone)
        # Round-trip catches nonexistent wall times; differing folds require clarification.
        if start.astimezone(UTC).astimezone(self.zone).replace(tzinfo=None) != start.replace(
            tzinfo=None
        ):
            return "ambiguous_time"
        if start.replace(fold=0).utcoffset() != start.replace(fold=1).utcoffset():
            return "ambiguous_time"
        if start.astimezone(UTC) - self.now.astimezone(UTC) < timedelta(
            hours=self.rules["minimum_notice_elapsed_hours"]
        ):
            return "notice"
        horizon = self.now.date() + timedelta(
            days=self.rules["maximum_local_date_offset_days_inclusive"]
        )
        if start.date() > horizon:
            return "horizon"
        if (
            (start.hour * 60 + start.minute) % self.rules["start_grid_minutes"]
            or start.second
            or start.microsecond
        ):
            return "grid"
        windows = self.hours(start.date())
        if not windows:
            return "closed"
        if not any(
            start.date() == end.date()
            and opening <= start.strftime("%H:%M")
            and end.strftime("%H:%M") <= closing
            for opening, closing in windows
        ):
            return "closing"
        return None

    def alternatives(self, slots, calendar, exclude_id=None):
        result = []
        first_day = self.now.date()
        last_offset = int(self.rules["maximum_local_date_offset_days_inclusive"])
        for offset in range(last_offset + 1):
            day = first_day + timedelta(days=offset)
            if not self.hours(day):
                continue
            for minute in range(0, 1440, int(self.rules["start_grid_minutes"])):
                start = datetime.combine(day, time(minute // 60, minute % 60), self.zone)
                candidate = self.proposal(slots | {"selected_start": start.isoformat()})
                if self.rejection(candidate) is None and calendar.available(
                    candidate["start"], candidate["occupied_until"], exclude_id
                ):
                    result.append(candidate["start"])
                    if len(result) == self.rules["max_slot_options_per_offer"]:
                        return result
        return result
