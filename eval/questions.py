"""Evaluation questions for the Fitness Data Analyst, each with hand-checked gold SQL.

Written before any model has been run. Rules for the gold SQL:
- Never ROUND: the scorer rounds every number to 2 decimal places itself.
- Day of week and hour of day are returned as integers (CAST), 0 = Sunday ... 6 = Saturday.
- Project definitions (docs/success_criteria.md, section 8):
    non-wear day = total_steps = 0 AND sedentary_minutes = 1440
    worn day     = any day that is not a non-wear day
    workout day  = very_active_minutes + fairly_active_minutes >= 30
- sleep_date is the day the person woke up, so "the day after a night's sleep" has the SAME date.

Fields: id, category, difficulty (easy / medium / hard), ordered (True if row order matters),
source ("drafted" = drafted with AI help then checked by me, "mine" = written by me),
question, sql.
"""

QUESTIONS = [
    # ---------------- aggregate: one table, one number ----------------
    dict(id="agg_01", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="How many users are in the daily activity data?",
         sql="SELECT COUNT(DISTINCT user_id) FROM daily_activity"),
    dict(id="agg_02", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="What is the average number of steps per day, across every day in the daily activity data?",
         sql="SELECT AVG(total_steps) FROM daily_activity"),
    dict(id="agg_03", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="What is the highest number of steps anyone recorded in a single day?",
         sql="SELECT MAX(total_steps) FROM daily_activity"),
    dict(id="agg_04", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="On average, how many minutes does someone sleep per day, across all days with sleep data?",
         sql="SELECT AVG(total_minutes_asleep) FROM sleep_day"),
    dict(id="agg_05", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="What is the average weight in kilograms across all weight entries?",
         sql="SELECT AVG(weight_kg) FROM weight_log"),
    dict(id="agg_06", category="aggregate", difficulty="easy", ordered=False, source="drafted",
         question="What is the highest heart rate recorded in the data?",
         sql="SELECT MAX(max_bpm) FROM heart_rate_hourly"),

    # ---------------- filter: WHERE + aggregate ----------------
    dict(id="fil_01", category="filter", difficulty="easy", ordered=False, source="drafted",
         question="On how many days did someone record more than 10,000 steps?",
         sql="SELECT COUNT(*) FROM daily_activity WHERE total_steps > 10000"),
    dict(id="fil_02", category="filter", difficulty="medium", ordered=False, source="drafted",
         question="How many sleep records show less than 6 hours asleep?",
         sql="SELECT COUNT(*) FROM sleep_day WHERE total_minutes_asleep < 360"),
    dict(id="fil_03", category="filter", difficulty="easy", ordered=False, source="drafted",
         question="How many weight entries were typed in by hand rather than recorded by a smart scale?",
         sql="SELECT COUNT(*) FROM weight_log WHERE is_manual_report = 1"),
    dict(id="fil_04", category="filter", difficulty="medium", ordered=False, source="drafted",
         question="What is the average number of calories burned on days with more than 15,000 steps?",
         sql="SELECT AVG(calories) FROM daily_activity WHERE total_steps > 15000"),
    dict(id="fil_05", category="filter", difficulty="medium", ordered=False, source="drafted",
         question="How many hours of heart rate data have an average heart rate above 100 bpm?",
         sql="SELECT COUNT(*) FROM heart_rate_hourly WHERE avg_bpm > 100"),
    dict(id="fil_06", category="filter", difficulty="hard", ordered=False, source="drafted",
         question="What percentage (0 to 100) of sleep records show at least 7 hours asleep?",
         sql="SELECT 100.0 * SUM(total_minutes_asleep >= 420) / COUNT(*) FROM sleep_day"),

    # ---------------- group_by: one row per group ----------------
    dict(id="grp_01", category="group_by", difficulty="easy", ordered=False, source="drafted",
         question="What is each user's average daily steps, across all their days?",
         sql="SELECT user_id, AVG(total_steps) FROM daily_activity GROUP BY user_id"),
    dict(id="grp_02", category="group_by", difficulty="easy", ordered=False, source="drafted",
         flag="ambiguous: 'sleep records' can mean rows or the total_sleep_records column (found from dev results)",
         question="How many sleep records does each user have?",
         sql="SELECT user_id, COUNT(*) FROM sleep_day GROUP BY user_id"),
    dict(id="grp_03", category="group_by", difficulty="medium", ordered=False, source="drafted",
         question="For each user with weight data, what is their average weight in kilograms?",
         sql="SELECT user_id, AVG(weight_kg) FROM weight_log GROUP BY user_id"),
    dict(id="grp_04", category="group_by", difficulty="medium", ordered=False, source="drafted",
         question="What is each user's average time in bed, in minutes?",
         sql="SELECT user_id, AVG(total_time_in_bed) FROM sleep_day GROUP BY user_id"),
    dict(id="grp_05", category="group_by", difficulty="hard", ordered=False, source="drafted",
         question="For users with at least 20 days of activity data, what is their average very active minutes per day?",
         sql="""SELECT user_id, AVG(very_active_minutes) FROM daily_activity
                GROUP BY user_id HAVING COUNT(*) >= 20"""),
    dict(id="grp_06", category="group_by", difficulty="easy", ordered=False, source="drafted",
         question="How many days of activity data does each user have?",
         sql="SELECT user_id, COUNT(*) FROM daily_activity GROUP BY user_id"),

    # ---------------- dates: date filters, day of week, hour of day ----------------
    dict(id="dat_01", category="dates", difficulty="medium", ordered=False, source="drafted",
         question="Across every day in the data, which day of the week has the highest average steps? "
                  "Give the day as a number from 0 (Sunday) to 6 (Saturday).",
         sql="""SELECT CAST(strftime('%w', activity_date) AS INTEGER) AS weekday
                FROM daily_activity GROUP BY weekday ORDER BY AVG(total_steps) DESC LIMIT 1"""),
    dict(id="dat_02", category="dates", difficulty="medium", ordered=False, source="drafted",
         question="What is the average minutes asleep for each day of the week the person woke up on, "
                  "with the day as a number from 0 (Sunday) to 6 (Saturday)?",
         sql="""SELECT CAST(strftime('%w', sleep_date) AS INTEGER) AS weekday, AVG(total_minutes_asleep)
                FROM sleep_day GROUP BY weekday"""),
    dict(id="dat_03", category="dates", difficulty="easy", ordered=False, source="drafted",
         question="What were the total steps across all users on 1 May 2016?",
         sql="SELECT SUM(total_steps) FROM daily_activity WHERE activity_date = '2016-05-01'"),
    dict(id="dat_04", category="dates", difficulty="medium", ordered=False, source="drafted",
         question="At which hour of the day (0 to 23) are the most steps taken in total?",
         sql="""SELECT CAST(strftime('%H', activity_hour) AS INTEGER) AS hour
                FROM hourly_steps GROUP BY hour ORDER BY SUM(step_total) DESC LIMIT 1"""),
    dict(id="dat_05", category="dates", difficulty="medium", ordered=False, source="drafted",
         question="How many steps were taken in total from 12 to 18 April 2016 inclusive?",
         sql="""SELECT SUM(total_steps) FROM daily_activity
                WHERE activity_date BETWEEN '2016-04-12' AND '2016-04-18'"""),
    dict(id="dat_06", category="dates", difficulty="medium", ordered=False, source="drafted",
         question="Which date had the highest total steps, summed across all users?",
         sql="""SELECT activity_date FROM daily_activity
                GROUP BY activity_date ORDER BY SUM(total_steps) DESC LIMIT 1"""),
    dict(id="dat_07", category="dates", difficulty="hard", ordered=False, source="drafted",
         question="Across every day in the data, what is the average daily steps on weekends (Saturday and Sunday)?",
         sql="""SELECT AVG(total_steps) FROM daily_activity
                WHERE strftime('%w', activity_date) IN ('0', '6')"""),

    # ---------------- joins: more than one table ----------------
    dict(id="join_01", category="joins", difficulty="medium", ordered=False, source="drafted",
         question="What is the average daily steps on days when the user also has a sleep record for that date?",
         sql="""SELECT AVG(d.total_steps) FROM daily_activity d
                JOIN sleep_day s ON s.user_id = d.user_id AND s.sleep_date = d.activity_date"""),
    dict(id="join_02", category="joins", difficulty="hard", ordered=False, source="drafted",
         question="What were the average steps on the day after a night with at least 8 hours asleep?",
         sql="""SELECT AVG(d.total_steps) FROM sleep_day s
                JOIN daily_activity d ON d.user_id = s.user_id AND d.activity_date = s.sleep_date
                WHERE s.total_minutes_asleep >= 480"""),
    dict(id="join_03", category="joins", difficulty="medium", ordered=False, source="drafted",
         question="For users who have both weight and sleep data, what is each one's average minutes asleep?",
         sql="""SELECT user_id, AVG(total_minutes_asleep) FROM sleep_day
                WHERE user_id IN (SELECT user_id FROM weight_log) GROUP BY user_id"""),
    dict(id="join_04", category="joins", difficulty="medium", ordered=False, source="drafted",
         question="How many users have activity, sleep and heart rate data?",
         sql="""SELECT COUNT(*) FROM (
                    SELECT user_id FROM daily_activity INTERSECT
                    SELECT user_id FROM sleep_day INTERSECT
                    SELECT user_id FROM heart_rate_hourly)"""),
    dict(id="join_05", category="joins", difficulty="medium", ordered=False, source="drafted",
         question="For each user who has heart rate data, what is their average daily steps?",
         sql="""SELECT user_id, AVG(total_steps) FROM daily_activity
                WHERE user_id IN (SELECT user_id FROM heart_rate_hourly) GROUP BY user_id"""),
    dict(id="join_06", category="joins", difficulty="hard", ordered=False, source="drafted",
         question="On days with more than 12,000 steps, what was the average of each day's highest heart rate?",
         sql="""SELECT AVG(day_max) FROM (
                    SELECT d.user_id, d.activity_date, MAX(h.max_bpm) AS day_max
                    FROM daily_activity d
                    JOIN heart_rate_hourly h
                      ON h.user_id = d.user_id AND date(h.hour_start) = d.activity_date
                    WHERE d.total_steps > 12000
                    GROUP BY d.user_id, d.activity_date)"""),

    # ---------------- ranking: ORDER BY + LIMIT ----------------
    dict(id="rank_01", category="ranking", difficulty="easy", ordered=True, source="drafted",
         question="Which 5 users took the most steps in total over the whole period? List them highest first.",
         sql="""SELECT user_id FROM daily_activity
                GROUP BY user_id ORDER BY SUM(total_steps) DESC LIMIT 5"""),
    dict(id="rank_02", category="ranking", difficulty="medium", ordered=False, source="drafted",
         question="Which user has the highest average minutes asleep?",
         sql="""SELECT user_id FROM sleep_day
                GROUP BY user_id ORDER BY AVG(total_minutes_asleep) DESC LIMIT 1"""),
    dict(id="rank_03", category="ranking", difficulty="medium", ordered=True, source="drafted",
         question="Which 3 dates had the highest average steps per user? List them highest first.",
         sql="""SELECT activity_date FROM daily_activity
                GROUP BY activity_date ORDER BY AVG(total_steps) DESC LIMIT 3"""),
    dict(id="rank_04", category="ranking", difficulty="medium", ordered=False, source="drafted",
         question="Which user recorded the single highest heart rate, and what was it?",
         sql="""SELECT user_id, max_bpm FROM heart_rate_hourly
                ORDER BY max_bpm DESC LIMIT 1"""),
    dict(id="rank_05", category="ranking", difficulty="medium", ordered=True, source="drafted",
         question="Which 3 users burn the most calories per day on average? List them highest first.",
         sql="""SELECT user_id FROM daily_activity
                GROUP BY user_id ORDER BY AVG(calories) DESC LIMIT 3"""),
    dict(id="rank_06", category="ranking", difficulty="easy", ordered=False, source="drafted",
         question="Which user has the most weight entries?",
         sql="SELECT user_id FROM weight_log GROUP BY user_id ORDER BY COUNT(*) DESC LIMIT 1"),

    # ---------------- definitions: need the project's definitions (section 8) ----------------
    dict(id="def_01", category="definitions", difficulty="medium", ordered=False, source="drafted",
         question="How many non-wear days are in the data?",
         sql="SELECT COUNT(*) FROM daily_activity WHERE total_steps = 0 AND sedentary_minutes = 1440"),
    dict(id="def_02", category="definitions", difficulty="medium", ordered=False, source="drafted",
         question="How many workout days are there?",
         sql="""SELECT COUNT(*) FROM daily_activity
                WHERE very_active_minutes + fairly_active_minutes >= 30"""),
    dict(id="def_03", category="definitions", difficulty="medium", ordered=False, source="drafted",
         question="What is the average daily steps on worn days?",
         sql="""SELECT AVG(total_steps) FROM daily_activity
                WHERE NOT (total_steps = 0 AND sedentary_minutes = 1440)"""),
    dict(id="def_04", category="definitions", difficulty="medium", ordered=False, source="drafted",
         question="What is the average daily steps on workout days?",
         sql="""SELECT AVG(total_steps) FROM daily_activity
                WHERE very_active_minutes + fairly_active_minutes >= 30"""),
    dict(id="def_05", category="definitions", difficulty="hard", ordered=False, source="drafted",
         question="What is the average daily steps on worn days that were not workout days?",
         sql="""SELECT AVG(total_steps) FROM daily_activity
                WHERE NOT (total_steps = 0 AND sedentary_minutes = 1440)
                  AND very_active_minutes + fairly_active_minutes < 30"""),
    dict(id="def_06", category="definitions", difficulty="hard", ordered=False, source="drafted",
         question="How many users never had a workout day?",
         sql="""SELECT COUNT(*) FROM (
                    SELECT user_id FROM daily_activity GROUP BY user_id
                    HAVING MAX(very_active_minutes + fairly_active_minutes >= 30) = 0)"""),
    dict(id="def_07", category="definitions", difficulty="hard", ordered=False, source="drafted",
         question="Counting only worn days, which day of the week has the highest average steps? "
                  "Give the day as a number from 0 (Sunday) to 6 (Saturday).",
         sql="""SELECT CAST(strftime('%w', activity_date) AS INTEGER) AS weekday FROM daily_activity
                WHERE NOT (total_steps = 0 AND sedentary_minutes = 1440)
                GROUP BY weekday ORDER BY AVG(total_steps) DESC LIMIT 1"""),


        dict(id="agg_07", category="aggregate", difficulty="easy", ordered=False, source="mine",
         flag="ambiguous: 'per sleep record' can mean per row or per individual sleep (found from dev results)",
         question="On average, how many minutes per sleep record are spent awake in bed "
                  "(time in bed minus time asleep)?",
         sql="SELECT AVG(total_time_in_bed - total_minutes_asleep) FROM sleep_day"),
    dict(id="fil_07", category="filter", difficulty="easy", ordered=False, source="mine",
         question="On how many days did someone record more than 300 lightly active minutes?",
         sql="SELECT COUNT(*) FROM daily_activity WHERE lightly_active_minutes > 300"),
    dict(id="grp_07", category="group_by", difficulty="medium", ordered=False, source="mine",
         question="What is each user's total distance in kilometres over the whole period?",
         sql="SELECT user_id, SUM(total_distance_km) FROM daily_activity GROUP BY user_id"),
    dict(id="dat_08", category="dates", difficulty="hard", ordered=False, source="mine",
         question="Between midnight and 6am (hours 0 to 5), in how many hours did someone's "
                  "maximum heart rate go above 100 bpm?",
         sql="""SELECT COUNT(*) FROM heart_rate_hourly
                WHERE CAST(strftime('%H', hour_start) AS INTEGER) BETWEEN 0 AND 5
                  AND max_bpm > 100"""),
    dict(id="rank_07", category="ranking", difficulty="medium", ordered=False, source="mine",
         question="Which user has the highest average lightly active minutes per day, across all their days?",
         sql="""SELECT user_id FROM daily_activity
                GROUP BY user_id ORDER BY AVG(lightly_active_minutes) DESC LIMIT 1"""),
    dict(id="def_08", category="definitions", difficulty="hard", ordered=False, source="mine",
         question="What is the average minutes asleep on the night before a workout day?",
         sql="""SELECT AVG(s.total_minutes_asleep) FROM sleep_day s
                JOIN daily_activity d ON d.user_id = s.user_id AND d.activity_date = s.sleep_date
                WHERE d.very_active_minutes + d.fairly_active_minutes >= 30"""),
]

