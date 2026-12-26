"""Release 245: a job's schedule sentence read as times: its next run on the days it runs, and its day."""
from datetime import datetime, timezone

import pytest

from app import admin_jobs, job_clock

FRI = datetime(2026, 12, 18, 1, 0, tzinfo=timezone.utc)           # a trading day in both markets, 6:30 am in India
SAT = datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)           # a Saturday after Christmas, 11:30 am in India

INDIA_US = "India about 6:30 PM IST, US about 5:05 PM New York time, on trading days"
IPO = "India 7:40 AM and 8:10 PM IST, US 8:30 AM and 9:30 PM IST; bids every 15 minutes from 9:55 AM to 5:30 PM IST while an issue is open"


@pytest.mark.parametrize("schedule,now,label", [
    ("7:20 AM and 6:40 PM IST", SAT, "Sat 26 Dec, 6:40 PM IST"),
    (INDIA_US, SAT, "Mon 28 Dec, 6:30 PM IST"),                        # Admin said Sat 26 Dec
    ("Trading days from 7:30 PM IST, asked again every 20 minutes until the file is in", SAT, "Mon 28 Dec, 7:30 PM IST"),
    ("Saturday 9:00 AM IST", SAT, "Sat 2 Jan, 9:00 AM IST"),              # Admin said Sun 27 Dec
    ("Monday 9:00 AM IST", SAT, "Mon 28 Dec, 9:00 AM IST"),
    ("On the 1st of each month from 4:00 PM IST, checked every half hour", SAT, "Fri 1 Jan, 4:00 PM IST"),
    ("India 4:15 PM IST and US 4:50 PM New York time on trading days; the weekly digest on Saturday 8 AM IST", SAT, "Mon 28 Dec, 4:15 PM IST"),
    ("India 4:15 PM IST and US by 5:15 PM New York time on trading days; the weekly digest on Saturday 8 AM IST", SAT, "Mon 28 Dec, 4:15 PM IST"),
    ("US by 5:15 PM New York time on trading days", SAT, "Tue 29 Dec, 3:45 AM IST"),
    ("Every day at 8:30 PM IST", SAT, "Sat 26 Dec, 8:30 PM IST"),        # Admin named no next run
    ("Every day from 6:00 AM IST", SAT, "Sun 27 Dec, 6:00 AM IST"),
    ("Once a night from 4 AM IST", SAT, "Sun 27 Dec, 4:00 AM IST"),
    (IPO, SAT, "Sat 26 Dec, 8:10 PM IST"),                               # Admin read the US 8:30 AM as New York's
    ("US 8:30 AM New York time", SAT, "Sat 26 Dec, 7:00 PM IST"),
    ("US 6:00 AM New York time", SAT, "Sat 26 Dec, 4:30 PM IST"),
    ("Every quarter hour (09:15 to 15:30 IST) while the Indian market is open", SAT, None),
    ("Every hour from 8 AM to 9 PM IST", SAT, None),
    ("Every 5 minutes", SAT, None), ("Off", SAT, None), ("Once a day; a failed read is asked again in an hour", SAT, None), (None, SAT, None),
])
def test_the_next_run_is_on_a_day_the_job_runs(schedule, now, label):
    assert admin_jobs.next_run_label(schedule, now) == label


@pytest.mark.parametrize("schedule,now,times,spans", [
    ("7:20 AM and 6:40 PM IST", FRI, [440, 1120], []),
    (INDIA_US, FRI, [215, 1110], []),                       # Thursday's close in New York is 3:35 am on Friday in India
    (INDIA_US, SAT, [], []),                                 # New York was shut on Christmas Day, and India on a Saturday
    (INDIA_US, datetime(2026, 12, 19, 6, 0, tzinfo=timezone.utc), [215], []),     # a Saturday: Friday's close in New York is still to be read
    ("Every quarter hour (09:15 to 15:30 IST) while the Indian market is open", FRI, [], [[555, 930, 15]]),
    ("Every quarter hour (09:15 to 15:30 IST) while the Indian market is open", SAT, [], []),
    (IPO, FRI, [460, 510, 1210, 1290], [[595, 1050, 15]]),
    ("Every 5 minutes", SAT, [], [[0, 1440, 5]]), ("Every 5 seconds", SAT, [], [[0, 1440, 1]]),
    ("Every 10 minutes: tries what failed again and emails you when that doesn't work", SAT, [], [[0, 1440, 10]]),
    ("Every minute while the Indian or US market is open", FRI, [], [[555, 930, 1], [1200, 1590, 1]]),
    ("Every 5 minutes in market hours", FRI, [], [[555, 930, 5]]), ("Every hour from 8 AM to 9 PM IST", SAT, [], [[480, 1260, 60]]),
    ("Every 30 seconds from 3:14 to 3:40 PM IST; the day is stored after 3:40", FRI, [940], [[914, 940, 1]]),
    ("Every 30 minutes from 7 AM IST until each connected account has its day's read", SAT, [], [[420, 1440, 30]]),
    ("After each market's close, every 15 minutes until every stored page has it", FRI, [], []),
    ("Every day at 8:30 PM IST", SAT, [1230], []), ("Saturday 9:00 AM IST", SAT, [540], []), ("Monday 9:00 AM IST", SAT, [], []),
    ("Every day", SAT, [], []), ("Off", SAT, [], []), ("Every few hours, looked at every 15 minutes", SAT, [], [[0, 1440, 15]]),
])
def test_a_jobs_day(schedule, now, times, spans):
    assert job_clock.day_plan(schedule, now) == {"times": times, "spans": spans}


def test_a_new_york_time_follows_the_season():
    assert job_clock.day_plan("US 5:05 PM New York time", datetime(2026, 7, 1, 6, 0, tzinfo=timezone.utc))["times"] == [155]
    assert job_clock.day_plan("US 5:05 PM New York time", FRI)["times"] == [215]
