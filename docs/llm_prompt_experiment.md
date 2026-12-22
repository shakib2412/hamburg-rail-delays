# Prompt experiment: metric formulas and table notes

Run on 2026-12-23 with `qwen2.5-coder:14b` through Ollama.

**Change tested.** The system prompt got a list of what each count column means, the exact
rate formulas, a warning never to average the rate columns, which table has which columns and
join keys, and a GROUP BY rule. The 25 original questions served as the tuning set. Ten new
questions (`eval/questions_holdout.json`, ids 101 to 110) were written and their gold SQL
checked against the fact table *before* the change, and were not used to tune the prompt.

| Set | Before | After |
|---|---:|---:|
| Original 25 | 17 of 25 | 17 of 25 |
| Holdout 10 | 6 of 10 | 5 of 10 |

**Result: the change did not help.** On the original questions the score stayed at 17 of 25:
three questions were fixed (6, 9, 12) and three others broke (18, 20, 23). On the holdout
questions it fell from 6 to 5 of 10. The model still averaged the per-row rate columns
(`avg(punctuality_rate)`) and still used columns that the table does not have (`year_month` in
`mart_weekday_hour`, `is_public_holiday` in `mart_daily_performance`), although the new prompt
said both explicitly. Because the holdout score got worse, the app keeps the earlier prompt.

A more promising next step is structural rather than more prompt text: give the model views
without the per-row rate columns, so the only way to a rate is through the summed counts.

## Per question

### Original 25

| # | Before | After |
|---:|---|---|
| 1 | correct | correct |
| 2 | correct | correct |
| 3 | correct | correct |
| 4 | wrong | wrong |
| 5 | correct | correct |
| 6 | error | correct |
| 7 | correct | correct |
| 8 | correct | correct |
| 9 | wrong | correct |
| 10 | correct | correct |
| 11 | correct | correct |
| 12 | wrong | correct |
| 13 | correct | correct |
| 14 | correct | correct |
| 15 | correct | correct |
| 16 | error | wrong |
| 17 | error | error |
| 18 | correct | wrong |
| 19 | error | error |
| 20 | correct | wrong |
| 21 | correct | correct |
| 22 | correct | correct |
| 23 | correct | error |
| 24 | correct | correct |
| 25 | error | wrong |

### Holdout 10

| # | Before | After |
|---:|---|---|
| 101 | correct | correct |
| 102 | correct | correct |
| 103 | correct | correct |
| 104 | error | error |
| 105 | correct | correct |
| 106 | correct | wrong |
| 107 | error | error |
| 108 | wrong | wrong |
| 109 | correct | correct |
| 110 | error | wrong |
