# PCSO Lotto Analyzer

A small web app that runs on your own computer. It reads your PCSO results Excel file,
lets you add new results (saved straight back into the Excel file), shows statistics for
Ultra Lotto 6/58, Grand Lotto 6/55, Super Lotto 6/49, Mega Lotto 6/45 and Lotto 6/42, and suggests
at least 5 combinations per game.

> **Honest note:** lotto draws are random. Every combination has the same chance
> (1 in 40,475,358 for 6/58). The suggested combinations are *statistically informed*
> picks, not predictions. The app has a "Reality check" button that replays past draws
> so you can see this for yourself.

## Run it on Windows

1. **Install Python (one time).** Go to https://www.python.org/downloads/, download
   Python 3, run the installer and **tick "Add python.exe to PATH"** on the first screen.
2. **Put the files in one folder**, for example `C:\lotto-result-app\`:
   `START_APP.bat`, `server.py`, `analysis.py`, `requirements.txt`, the `static` folder,
   and your Excel file (`lotto results - ... .xlsx`).
3. **Double-click `START_APP.bat`.** The first time, it installs what it needs (about a
   minute, needs internet). Then your browser opens at http://127.0.0.1:8765
4. Keep the black window open while you use the app. Close it (or press Ctrl+C) to stop.

If the browser doesn't open by itself, open it and go to the address shown in the
window (usually http://127.0.0.1:8765).

## Run it on a Mac (Safari works)

1. **Install Python (one time).** Go to https://www.python.org/downloads/macos/, download
   the latest Python 3 installer and run it.
2. **Put the files in one folder**, for example `Documents/lotto-result-app`, together with
   your Excel file.
3. **Right-click `START_APP.command` → Open → Open.** (macOS asks this the first time
   because the file was downloaded. After that you can just double-click it.)
   The first time it installs what it needs (about a minute, needs internet).
   Then Safari (or your default browser) opens at http://127.0.0.1:8765
4. Keep the Terminal window open while you use the app. Press Ctrl+C or close it to stop.

If macOS says the file can't be opened, open the **Terminal** app and type `bash `
(with a space), drag `START_APP.command` into the Terminal window, and press Return.

Safari 16 or newer (macOS Ventura or later, or an updated Monterey/Big Sur) is recommended.

## Using it

- **Game tabs** at the top switch between the four games.
- **＋ Add result**: pick the game, date and the 6 numbers (jackpot and winners are
  optional), then *Save to Excel*. A new row is added to that game's sheet. If that
  date already has a result, it asks whether to replace it.
- **✕ in "Latest results"** deletes a row from the Excel file (handy for typos).
- **⇪ Upload Excel**: load a different or updated workbook. It replaces the current one.
- **Suggested combinations**: choose a strategy (Pattern, the default, or Balanced, Hot, Overdue,
  or Pure random as a control), Top 5 / 8 / 10, *New set* for a different batch, *Copy* to copy them.
- **Pattern finder**: shows the top 10 numbers by pattern score (overall frequency plus a bonus
  for the last 30 draws) and replays past draws to check whether any pattern beat chance.

**Close the Excel file in Excel (or Numbers) before saving a result from the app.** Windows locks
open files; the app will tell you if it can't save.

Every change first saves a copy of the previous workbook in the `backups` folder
(the 30 most recent are kept), so nothing is lost if something goes wrong.

## Excel format

One sheet per game, named `6-58`, `6-55`, `6-49`, `6-45`, `6-42`, with a header row and columns:

| LOTTO GAME | COMBINATIONS | DRAW DATE | JACKPOT (PHP) | WINNERS |
|---|---|---|---|---|
| Ultra Lotto 6/58 | 03-15-36-22-58-46 | 3-Jan-2025 | 302581488.4 | 0 |

The app uses the most recently changed `.xlsx` file in its folder as the database
(the file name is shown at the top of the app). A game whose sheet is missing or has
fewer than 10 results shows a message instead of the analysis. Adding a result for it
from the app creates the sheet if needed.

## What the analysis does

- **Frequency and z-score** for every number against the expected count.
- **Hot / cold**: counts in the last 30 draws.
- **Overdue**: draws since a number last appeared, compared to its usual gap.
- **Pairs and trios** drawn together most often.
- **Odd/even and low/high mixes**, observed vs. the exact hypergeometric probabilities.
- **Sum of the six numbers**, with the common range (mean ± 1 standard deviation).
- **Repeats from the previous draw, consecutive numbers, groups of ten.**
- **Chi-square randomness test**: checks whether the counts fit a fair random draw.
- **Walk-forward backtest**: replays the last 40 draws using only earlier data.

**How picks are made:** each number gets a weight from its all-time frequency, recent
form and overdue ratio (the strategy changes the mix). Thousands of weighted random
combinations are generated, and only those with the most common patterns are kept
(2–4 odd, 2–4 low, sum in the common range, at most one consecutive pair, at most 3 from
the same group of ten, never drawn before). They are ranked by weight and by how often
their pairs have appeared, and the top ones are shown, with no two picks sharing more
than 2 numbers.
