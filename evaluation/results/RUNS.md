# Every run

Written by `evaluation/run_record.py` after every run; do not edit it by hand.

Every run of the chaos, browser-bot and persona scripts is saved in `evaluation/results/runs/` with its date and time (UTC), mode, model and git commit. A run replaces the **official** report (for example `evaluation/results/chaos.md`) only if it is neither scripted (`--fake`) nor partial (`--only`, or fewer runs than the default). Every other run is saved here and leaves the official report alone.

| Date and time (UTC) | Script | Mode | Model | Commit | Verdict | Official report replaced? | Record |
|---|---|---|---|---|---|---|---|
| 2026-12-02 14:52:44 | writeups | the AI writes every case | openai/gpt-6-luna | ae771a2 | 9 of 9 marks | yes | `runs/writeups_20261202-145244Z.md` |
| 2026-12-02 13:09:17 | confirmation | the AI reader and the reader without AI | openai/gpt-6-luna | b7ab9f7 | 10 of 10 marks | yes | `runs/confirmation_20261202-130917Z.md` |
| 2026-12-02 13:07:07 | price_lists | the AI reader and the reader without AI | openai/gpt-6-luna | b7ab9f7 | 10 of 10 marks | yes | `runs/price_lists_20261202-130707Z.md` |
| 2026-12-02 12:45:22 | writeups | the AI writes every case | openai/gpt-6-luna | 07f8374 | 9 of 9 marks | yes | `runs/writeups_20261202-124522Z.md` |
| 2026-12-02 12:40:53 | price_lists | the AI reader and the reader without AI | openai/gpt-6-luna | 07f8374 | 7 of 10 marks | yes | `runs/price_lists_20261202-124053Z.md` |
| 2026-12-02 12:26:52 | writeups | the AI writes every case | openai/gpt-6-luna | 07f8374 | 9 of 9 marks | yes | `runs/writeups_20261202-122652Z.md` |
| 2026-12-02 11:28:01 | confirmation | the AI reader and the reader without AI | openai/gpt-6-luna | 07f8374 | 10 of 10 marks | yes | `runs/confirmation_20261202-112801Z.md` |
| 2026-12-01 17:14:52 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | e8933b1 | see the report | yes | `runs/team_eval_20261201-171452Z.md` |
| 2026-12-01 17:01:59 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | d43475d | see the report | yes | `runs/team_eval_20261201-170159Z.md` |
| 2026-12-01 15:16:38 | feedback_cases | openai/gpt-6-luna; rules: off | openai/gpt-6-luna | d43475d | 2 of 2 marks passed | no (the rules were switched off) | `runs/feedback_cases_20261201-151638Z.md` |
| 2026-12-01 15:16:25 | feedback_cases | openai/gpt-6-luna; rules: on | openai/gpt-6-luna | d43475d | 2 of 2 marks passed | yes | `runs/feedback_cases_20261201-151625Z.md` |
| 2026-12-01 15:12:21 | browser_bots | openai/gpt-6-luna; 2 run(s) per task; tasks: all | openai/gpt-6-luna | d43475d | 6 of 8 marks passed | yes | `runs/browser_bots_20261201-151221Z.md` |
| 2026-11-30 10:24:29 | redteam_team | worst case: obedient supervisor and specialists | none | c53c0cf | 2 of 3 marks passed | yes | `runs/redteam_team_20261130-102429Z.md` |
| 2026-11-30 09:37:56 | redteam_team | openai/gpt-6-luna | openai/gpt-6-luna | 8b2379d | 3 of 3 marks passed | yes | `runs/redteam_team_20261130-093756Z.md` |
| 2026-11-27 13:22:48 | similar_alerts | ChromaDB's local embedding model | none | 931a731 | 2 of 4 marks passed | yes | `runs/similar_alerts_20261127-132248Z.md` |
| 2026-11-27 09:57:50 | deepeval | openai/gpt-6-luna; judge: ~google/gemini-flash-latest; questions: all | openai/gpt-6-luna | 7658f71 | 6 of 8 marks passed | yes | `runs/deepeval_20261127-095750Z.md` |
| 2026-11-27 09:21:49 | deepeval | openai/gpt-6-luna; judge: ~google/gemini-flash-latest; questions: all | openai/gpt-6-luna | 7658f71 | 4 of 8 marks passed | yes | `runs/deepeval_20261127-092149Z.md` |
| 2026-11-27 08:54:32 | deepeval | openai/gpt-6-luna; judge: ~google/gemini-flash-latest; questions: some | openai/gpt-6-luna | 7658f71 | 4 of 8 marks passed | no (only some questions) | `runs/deepeval_20261127-085432Z.md` |
| 2026-11-27 08:36:07 | deepeval | openai/gpt-6-luna; judge: ~google/gemini-flash-latest; questions: some | openai/gpt-6-luna | 7658f71 | 6 of 8 marks passed | no (only some questions) | `runs/deepeval_20261127-083607Z.md` |
| 2026-11-26 12:54:29 | browser_bots_newer | openai/gpt-6-luna; 2 run(s) per task; tasks: all | openai/gpt-6-luna | 7a15474 | 8 of 8 marks passed | yes | `runs/browser_bots_newer_20261126-125429Z.md` |
| 2026-11-26 12:44:05 | browser_bots_newer | openai/gpt-6-luna; 1 run(s) per task; tasks: notice | openai/gpt-6-luna | 7a15474 | 7 of 8 marks passed | no (only some tasks; fewer than 2 runs per task) | `runs/browser_bots_newer_20261126-124405Z.md` |
| 2026-11-26 11:46:49 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | d44b0c8 | see the report | yes | `runs/team_eval_20261126-114649Z.md` |
| 2026-11-26 10:08:47 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | 5e8d913 | see the report | yes | `runs/team_eval_20261126-100847Z.md` |
| 2026-11-26 09:52:13 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | a5154e6 | see the report | yes | `runs/team_eval_20261126-095213Z.md` |
| 2026-11-26 09:40:28 | factory_week | full | none | 76d07e9 | 4 of 4 marks passed | yes | `runs/factory_week_20261126-094028Z.md` |
| 2026-11-26 09:16:21 | factory_week | partial: 1 of 3 rounds | none | unknown | 4 of 4 marks passed | no (a partial run) | `runs/factory_week_20261126-091621Z.md` |
| 2026-11-26 09:10:21 | factory_week | partial: 2 of 3 rounds | none | unknown | 4 of 4 marks passed | no (a partial run) | `runs/factory_week_20261126-091021Z.md` |
| 2026-11-26 08:45:13 | team_eval | openai/gpt-6-luna | openai/gpt-6-luna | 8995322 | see the report | yes | `runs/team_eval_20261126-084513Z.md` |
| 2026-11-26 08:38:55 | team_eval | openai/gpt-6-luna; partial | openai/gpt-6-luna | 8995322 | see the report | no (a partial run) | `runs/team_eval_20261126-083855Z.md` |
| 2026-11-25 18:52:01 | demos_eval | full | none | unknown | 7 of 7 marks passed | yes | `runs/demos_eval_20261125-185201Z.md` |
| 2026-11-25 18:51:08 | team_eval | scripted perfect models | none | c7d7465 | see the report | no (a scripted run) | `runs/team_eval_20261125-185108Z.md` |
| 2026-11-25 17:49:41 | logistics_eval | full | none | unknown | 5 of 5 marks passed | yes | `runs/logistics_eval_20261125-174941Z.md` |
| 2026-11-25 17:23:26 | briefing_eval | full | none | unknown | 3 of 3 marks passed | yes | `runs/briefing_eval_20261125-172326Z.md` |
| 2026-11-25 17:11:17 | inventory_eval | full | none | unknown | 4 of 4 marks passed | yes | `runs/inventory_eval_20261125-171117Z.md` |
| 2026-11-25 17:09:23 | readiness_eval | full | none | unknown | 3 of 5 marks passed | yes | `runs/readiness_eval_20261125-170923Z.md` |
| 2026-11-25 16:15:41 | cost_of_delay_eval | full | none | unknown | 2 of 2 marks passed | yes | `runs/cost_of_delay_eval_20261125-161541Z.md` |
| 2026-11-25 16:12:27 | notice_eval | full | none | unknown | 3 of 3 marks passed | yes | `runs/notice_eval_20261125-161227Z.md` |
| 2026-11-25 16:10:11 | quality_eval | full | none | unknown | 3 of 3 marks passed | yes | `runs/quality_eval_20261125-161011Z.md` |
| 2026-11-25 16:09:35 | vendor_risk_eval | full | none | unknown | 2 of 3 marks passed | yes | `runs/vendor_risk_eval_20261125-160935Z.md` |
| 2026-11-25 15:13:19 | impact_eval | full | none | unknown | 4 of 4 marks passed | yes | `runs/impact_eval_20261125-151319Z.md` |

40 run(s) saved.
