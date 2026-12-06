from datetime import datetime, timedelta, timezone
import pandas as pd


FOMC_DATES_2026_2027 = [
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
    "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
    "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-16",
    "2027-07-28", "2027-09-15", "2027-10-27", "2027-12-08",
]


def _is_us_dst(dt_utc: datetime) -> bool:
    year = dt_utc.year
    mar_sundays = pd.date_range(f"{year}-03-01", f"{year}-03-31", freq="W-SUN")
    nov_sundays = pd.date_range(f"{year}-11-01", f"{year}-11-30", freq="W-SUN")
    mar_start = mar_sundays[1].to_pydatetime().replace(tzinfo=timezone.utc)
    nov_end = nov_sundays[0].to_pydatetime().replace(tzinfo=timezone.utc)
    return mar_start <= dt_utc < nov_end


def get_events_for_date_utc(day_utc: datetime, selected_events: list[str]) -> list[datetime]:
    events: list[datetime] = []
    year, month = day_utc.year, day_utc.month
    month_days = pd.date_range(
        f"{year}-{month:02d}-01",
        pd.Timestamp(f"{year}-{month:02d}-01") + pd.offsets.MonthEnd(0),
        freq="D",
    )
    fridays = list(month_days[month_days.weekday == 4])
    wednesdays = list(month_days[month_days.weekday == 2])
    thursdays = list(month_days[month_days.weekday == 3])

    dst = _is_us_dst(day_utc)
    release_hr = 12 if dst else 13
    fomc_hr = 18 if dst else 19

    if "NFP" in selected_events and fridays and fridays[0].date() == day_utc.date():
        events.append(datetime(year, month, fridays[0].day, release_hr, 30, tzinfo=timezone.utc))

    if "CPI" in selected_events and len(wednesdays) >= 2 and wednesdays[1].date() == day_utc.date():
        events.append(datetime(year, month, wednesdays[1].day, release_hr, 30, tzinfo=timezone.utc))

    if "GDP" in selected_events and thursdays and thursdays[-1].date() == day_utc.date():
        events.append(datetime(year, month, thursdays[-1].day, release_hr, 30, tzinfo=timezone.utc))

    if "PCE" in selected_events and fridays and fridays[-1].date() == day_utc.date():
        events.append(datetime(year, month, fridays[-1].day, release_hr, 30, tzinfo=timezone.utc))

    if "FOMC" in selected_events and day_utc.strftime("%Y-%m-%d") in FOMC_DATES_2026_2027:
        events.append(datetime(year, month, day_utc.day, fomc_hr, 0, tzinfo=timezone.utc))

    return events


def is_in_news_blackout(
    now_utc: datetime | None = None,
    pre_hours: float = 2.5,
    post_hours: float = 4.0,
    selected_events: list[str] | None = None,
) -> tuple[bool, str | None]:
    if selected_events is None:
        selected_events = ["NFP", "CPI", "FOMC", "GDP", "PCE"]

    ts = now_utc or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)

    pre_delta = timedelta(hours=pre_hours)
    post_delta = timedelta(hours=post_hours)

    for day_offset in (-1, 0, 1):
        check_day = datetime(ts.year, ts.month, ts.day, tzinfo=timezone.utc) + timedelta(days=day_offset)
        for ev_dt in get_events_for_date_utc(check_day, selected_events):
            if (ev_dt - pre_delta) <= ts <= (ev_dt + post_delta):
                return True, ev_dt.strftime("%Y-%m-%d %H:%M UTC")

    return False, None