# Model comparison

`cases.json` holds closed issues, the commit before their fix, how many comments the session may see, and facts that turned out to be true. `./ai-agent eval` lets each model answer on the old code and looks for the facts. The issue text comes from GitHub.

## 2026-12-26, skill `answer`, 12 cases

| Model | Facts | API price per answer | Wrong or missing |
|---|---|---|---|
| Haiku | 23 of 33 | 0.01 USD | #42 blames the wrong entity; #161 misses the second file; #130 finds no cause; #154 misses that a write clears other bits |
| Sonnet | 33 of 33 | 0.13 USD | nothing |
| Opus | 33 of 33 | 0.39 USD | nothing |

Decision: Sonnet writes all answers. Opus repeats a failed session and redrafts after a note of the maintainer.

#74 was counted by hand: Sonnet and Opus stated the second fact in words the pattern did not know. The pattern was corrected afterwards.

Limits: one run per case, facts found by patterns, and a missing fact says nothing about wrong statements, so the answers have to be read. `triage` was not compared. No model could open screenshots, logs or the V119 PDF at that time.

## 2026-12-26, attachments and the V119 text added

Sonnet again on #5, #42, #113, #127 and #154: all facts found, 0.09 to 0.31 USD per answer. What it could not do before:

- #5: names register 234 (AC Couple) from the attached log of 9 MB.
- #42: notices that the attached log belongs to another problem.
- #127: compares the inverter screen (22.2 A) with Home Assistant (2.27 A).
- #154: confirms the bits of register 326 in V119, and that V119 does not describe register 242.

Sessions of `eval` have no web access, because the solutions of closed cases are online.

## 2026-12-29, `unknowns` split from `doubt`

Until now `doubt` also named facts that the comment itself called unknown. 13 of 19 drafts that were left for the maintainer had a doubt, and 14 of the 19 were then published without an edit.

Sonnet on all 12 cases: 33 of 33 facts, 1.67 USD. One run on five discussions whose answers were held back before (#109, #135, #147, #151, #160): 0.89 USD. All 17 answers were read. Each unknown is worded as unknown or as a question in the comment.

- Three of the five would now be published. #151 (safe mode) and #160 (jump in history) stay with the maintainer because of their topic.
- `ask_reporter` often carries advice next to the question (#109, #160), so a doubt keeps stopping it.

Limits: `doubt` was empty in all 17 answers, so this does not show that the model still reports a real one. After about 20 more published answers, check the threads that `./ai-agent report` lists as published with something unknown.
