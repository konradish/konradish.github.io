# Charts on the home page: what the data says

The "Local LLM benchmarks" entry on the home page now has one small chart under its sentence about the batch-size result. Every number on it is read from [konradish/local-llm-benchmarks](https://github.com/konradish/local-llm-benchmarks) at one commit:

`cc15dd6a04ea50d4d281d40948f6a3e56da4edbb`

This report lists the measurement behind each sentence of the entry, the places where the home page text and the data differ, what was drawn and what was left out. Paths below are in the benchmark repository at that commit unless they start with `content/`, `templates/`, `static/`, `tests/` or `tools/`.

On 2026-11-29 he approved a reworded version of the "The part that mattered" sentence, after this report found four phrases that said more than the data does. It now reads: raising the micro-batch size from the default 512 to 2048 took prompt reading from 445 to 1,087 tokens/s, with no change in writing speed from an empty context; with a 64K context already filled, an f16 KV cache wrote about 20% faster than q8_0 (38.1 against about 31 tokens/s); the usual knobs did almost nothing. The numbers are the data's (445 and 1,087 are the write-up's rounding of 444.61 and 1,086.91; 38.1 and about 31 are the README's). The rest of the entry is as he wrote it. The quotations of the OLD sentence in the tables below are kept as the record of what was checked.

Two checkers went over the first version of this work. What they found and what changed is at the end.

## The measurement behind each sentence

`data/hydra-ledger.jsonl` has one run on each line. Each result is `[mean of three repetitions, deviation]` in tokens/s. `pp4096` is prompt reading on a 4,096-token prompt, `tg128` is writing 128 tokens from an empty context, `tg128_d8192` is the same with 8,192 tokens already in the context, `tg64_d65000` is writing with 65,000 tokens already in the context, one repetition (`methodology.md` lines 9 to 12).

| Home page (`content/home.yaml`) | What the repository has | Where |
|---|---|---|
| "measured on two machines I run at home" (line 41) | The same words. The 8 GB box is the controlled set; the 16 GB desktop rows are "collected earlier, not controlled" | `README.md` lines 3 to 6, 20 to 23 |
| "I hill-climbed a 35B model one change at a time" (line 42) | "One change per run, compared against a named baseline" | `methodology.md` line 22 |
| "with the noise floor measured" (line 42) | Two identical runs: writing 50.38 and 50.63 (0.25 apart), reading 476.39 and 475.59 | `methodology.md` line 23; ledger lines 1 and 2, `tg128` and `pp512` |
| "ran a 125B model on the 8 GB card" (line 43) | Qwen3.8-Flash-Next, 125B, on the RTX 2080 8 GB | `README.md` line 19; `results/hydra-rtx2080-flash-next-125b.md` line 3 |
| "one batch-size setting took prompt reading from about 450 to about 1,090 tokens/s" (line 46) | 444.61 to 1,086.91 at the same layer count. The write-up prints "445 to 1,087"; the README prints "~450 to ~1,090" | ledger lines 7 (`N33-ub512`) and 9 (`U-n33-ub2048`), `pp4096`; `results/hydra-rtx2080-35b-a3b.md` line 35; `README.md` line 27 |
| "with no loss in writing speed" (line 47) | 49.44 and 49.44 | ledger lines 7 and 9, `tg128` |
| "an f16 KV cache beat q8_0 by 20% at 64K context" (line 47) | Writing with 65,000 tokens already in the context: 38.11 with f16, and 32.15 and 31.19 in two runs with q8_0 at the same layer count. The README says "38.1 tokens/s against about 31 for q8_0 (+20%)" | ledger lines 22, 14 and 24, `tg64_d65000`; `README.md` line 28; `results/hydra-rtx2080-35b-a3b.md` line 56 |
| "The usual knobs (CPU governor, thread count) did nothing" (line 48) | Governor: 38.39 against 38.11 at 65K, and 52.04 and 52.25 against 52.48 in the chat setup. Threads 12, 14, 16: 52.11, 52.48, 53.0 | ledger lines 30 and 22; 31, 32 and 19; 27, 19 and 26; `README.md` line 29; `results/hydra-rtx2080-35b-a3b.md` lines 82 and 83 |
| Table: "35B model at 64K context", writes 48, reads 1,040 (line 56) | 48.16 and 1,039.83 | ledger line 22 (`C64-n36-ub2048-kvf16`), `tg128` and `pp4096`; `README.md` line 16 |
| Table: "125B model", writes 39, reads 460 (line 57) | 39.2 and 459.9 | `data/strata-scoreboard.csv` line 26 (`E4-fb-mp08-pf02`), `decode_tok_s` and `read_tok_s`; `README.md` line 19 |
| Table: "highest quant that fits (Q8_0)", writes 34 (line 58) | 33.79 | ledger line 37 (`C64-Q80-n38`), `tg128`; `README.md` line 18 |

Every number in the entry is in the data, at the README's rounding or rounded to a whole number. That is a statement about digits. Several of the entry's phrases name a condition, a count or a result more firmly or more loosely than the data does; those are the next section.

## Where the home page and the data differ

None of these is a wrong number. Each is a place where the page says less than the data, says it another way, or uses one phrase for two things. Items 1 to 4 and 9 are now fixed in the reworded sentence; the rest are left as he wrote them, and are his to decide.

1. **"by 20%" names no metric.** `content/home.yaml` line 47 says an f16 KV cache "beat q8_0 by 20% at 64K context". The data names the metric: writing speed with 65,000 tokens already in the context (`tg64_d65000`; `methodology.md` line 12), one repetition a run. f16 wrote 38.11 (ledger line 22). q8_0 wrote 32.15 (line 14), 31.19 in a repeat (line 24) and 31.26 with one layer fewer on the CPU (line 13). f16 wrote 18.5%, 22.2% and 21.9% more than those three. The README prints "38.1 tokens/s against about 31 for q8_0 (+20%)" (line 28); those two figures give +22.9%. Prompt reading and writing from an empty context were the same with either cache (lines 14 and 22: 1,036.97 and 1,039.83 reading, 47.57 and 48.16 writing). One-repetition numbers repeat to about 1 token/s (`methodology.md` line 23).
2. **"one batch-size setting" is the micro-batch, and the faster run was given two flags.** The repository calls it the micro-batch, `-ub` (`README.md` line 27). The faster run's flags are `-b 4096 -ub 2048` (ledger line 9); the slower run has neither flag (line 7). The data points at `-ub`: three runs hold `-b 4096` while `-ub` changes, at 34 or 35 layers on the CPU, and reading follows `-ub`: 690.47 at 1024, 843.61 at 1536, 1,054.46 at 2048 (lines 17, 16 and 13); and a run with `-b 2048 -ub 1024` read 739.82 at 31 layers (line 21). So the data bears the README out. The chart labels the bars `-ub 512` and `-ub 2048`, as the README does, and its caption says "by micro-batch", his name for the setting.
3. **"about 450 to about 1,090" is the README's rounding of 444.61 and 1,086.91.** `README.md` line 27 against ledger lines 7 and 9. The chart prints 445 and 1,087, which is how the write-up prints the same pair (`results/hydra-rtx2080-35b-a3b.md` line 35).
4. **"no loss in writing speed" holds from an empty context, and the setting costs memory.** 49.44 and 49.44 (ledger lines 7 and 9, `tg128`). With 8,192 tokens already in the context the same two runs wrote 47.31 and 46.21 (`tg128_d8192`): 1.10 tokens/s less, 2.3%, which is more than four times the 0.25 tokens/s that two identical runs differed by (`methodology.md` line 23). The pair at 34 layers shows the same shape: 48.49 to 48.88 from an empty context, 46.97 to 46.54 at 8K (lines 8 and 10). The write-up prints these columns (lines 28 to 31) and says the change "costs essentially nothing on writing" (line 23). The faster run also used 1,524 MiB more VRAM (6,138 to 7,662; lines 7 and 9), which the README gives as about 1.5 GB, the same as three layers of the model moved off the GPU (line 27); each such layer costs about 1% of write speed (write-up line 36). The page gives neither.
5. **"at 64K context" means two things on the page.** In the sentence (`content/home.yaml` line 47) it means the context is full: the 20% is writing with 65,000 tokens in it. In the table row "35B model at 64K context" (line 56) it names the setup: the 48 is 48.16, `tg128`, writing from an empty context in the setup that can hold a 64K context (ledger line 22). With 65,000 tokens in that context the same run wrote 38.11. The README row says both: "48.2" and "38.1 write with 65,000 tokens already in the context" (line 16).
6. **The table puts two methods in one column.** `content/home.yaml` lines 56 to 58. The 35B rows are `llama-bench`: 128 tokens written from an empty context, reading on a 4,096-token prompt. The 125B row is the Strata engine through a server with greedy decoding: 39.2 is "Write (short chat)" and 459.9 is "Read (12.5K prompt)" (`results/hydra-rtx2080-flash-next-125b.md` lines 9 and 13; `data/strata-scoreboard.csv` line 26). That write-up says sampling makes writing about 8% lower and "Real use is the sampled number" (line 19). The README puts the two in one table too, with a Setting column (lines 16 to 19).
7. **"highest quant that fits (Q8_0)" follows the README; the write-up names two, and "BF16 does not fit" is not a recorded run.** `content/home.yaml` line 58 and `README.md` line 18 say Q8_0. `results/hydra-rtx2080-35b-a3b.md` line 101 says "The highest quants that fit are Q8_0 (34.4 GiB) and Unsloth's UD-Q8_K_XL (35.8 GiB)", and the larger file ran with a 64K context at 39 layers on the CPU (ledger line 40, 33.6 writing). The same line says BF16 (64.6 GiB) does not fit; the ledger has no BF16 run, though `methodology.md` line 22 says a run that fails to fit is recorded. The row's 34 is the coding setup (33.79, line 37); the chat setup's Q8_0 wrote 35.11 (line 46).
8. **The table leaves the Q8_0 reading speed blank.** The data has it: 711.7 (ledger line 37, `pp4096`; `README.md` line 18 prints 712).
9. **"did nothing" is "did almost nothing" in the README, and thread count moved a little.** `content/home.yaml` line 48 against `README.md` line 29. Governor: 38.39 against 38.11 at 65K (ledger lines 30 and 22), and 52.04 and 52.25 against 52.48 in the chat setup (lines 31, 32 and 19). Threads 12, 14, 16: 52.11, 52.48, 53.0 (lines 27, 19 and 26), a rise of 0.89 tokens/s (1.7%) in one direction. That is more than the 0.25 between two identical runs, though the three 14-thread runs just named span 0.44. The write-up calls it "Flat" (line 83).
10. **"one change at a time" does not describe every pair.** `content/home.yaml` line 42, after `methodology.md` line 22 ("One change per run, compared against a named baseline"). The batch-size pair changes two flags (item 2). The quant runs change the quant and the number of layers on the CPU, and between Q4 and the rest the governor (ledger lines 22, 33, 35 and 37).
11. **"measured on two machines I run at home", and every number on the page is from one.** `content/home.yaml` line 41 matches `README.md` line 3. All the numbers in the entry are from the 8 GB box. The repository's `data/` folder has no raw runs from the 16 GB desktop; its figures are in `results/rtx4080-desktop.md`, which calls them single runs "quoted from my lab notes, not re-measured for this repo" (lines 5 to 7).
12. **The page gives two reading speeds for the 35B model at `-ub 2048`.** The chart has 1,087 and the table has 1,040. Both are right. The chart's run kept 33 layers on the CPU with a q8_0 KV cache (ledger line 9), a setup that cannot hold a 64K context: 34 layers already fails the 64K pass at `-ub 2048` (line 15, the third pass exits 1). The table's run kept 36 layers with an f16 cache and does hold one (line 22). The table row says "at 64K context"; the chart's caption does not name its setup.

## What was drawn

One chart: horizontal bars from one baseline, one colour, the value printed at the tip of each bar, no axis, no grid and no box. Bars suit a few values of one metric. The bar lengths come from the unrounded values.

### Prompt reading

Caption: "Prompt reading, tokens/s, by micro-batch. The 35B model on the RTX 2080 8 GB."

| Label | Printed | Value | Source |
|---|---|---|---|
| `-ub 512` | 445 | 444.61 | `data/hydra-ledger.jsonl` line 7, run `N33-ub512`, `result.pp4096[0]` |
| `-ub 2048` | 1,087 | 1,086.91 | `data/hydra-ledger.jsonl` line 9, run `U-n33-ub2048`, `result.pp4096[0]` |

This is the pair the write-up names: "Pair at the same layer count: `N33-ub512` to `U-n33-ub2048`: read 445 to 1,087" (`results/hydra-rtx2080-35b-a3b.md` line 35). The first run has no `-ub` flag, so it ran at the default, which the repository gives as 512 (`README.md` line 27; `scripts/make_table.py` line 43).

### Words and numbers in the caption

Each phrase is quoted from a line of the repository, and the script checks it is there:

| Phrase | Line |
|---|---|
| "Prompt reading", "tokens/s", "micro-batch", "The 35B model", "-ub 2048", "512" | `README.md` line 27 |
| "RTX 2080 8 GB" | `README.md` line 5 |

The joining words are not quoted: "by", "on the".

### The numbers table

The table under the chart is kept as it was. It is his text and stays typed in `content/home.yaml`. `content/charts/local-llm-benchmarks.yaml` now records the run behind each of its five cells (the last three rows of the first table in this report), and the gate fails if a cell stops matching.

## Left out, and why

### A second chart, write speed at each quant, was built and then taken off the page

It drew four bars for the 35B model, one for each quant, under the caption "Each step up in quant costs 6 to 14% of write speed. Tokens/s from an empty context for the 35B model on the 8 GB card." The first sentence is `README.md` line 30, whole.

| Label | Printed | Value | Source |
|---|---|---|---|
| Q4_K_M | 48.2 | 48.16 | `data/hydra-ledger.jsonl` line 22, run `C64-n36-ub2048-kvf16`, `result.tg128[0]` |
| Q5_K_XL | 42.1 | 42.13 | line 33, run `C64-Q5XL-n37`, `result.tg128[0]` |
| Q6_K | 39.5 | 39.51 | line 35, run `C64-Q6K-n37`, `result.tg128[0]` |
| Q8_0 | 33.8 | 33.79 | line 37, run `C64-Q80-n38`, `result.tg128[0]` |

Its numbers were right. Its first caption was not: it said "at 64K context" over bars that are `tg128`, writing 128 tokens from an empty context (`methodology.md` line 10). The sentence above it on the page uses "at 64K context" for writing with the context full, where the same four runs wrote 38.1, 34.7, 34.3 and 31.8 (`results/hydra-rtx2080-35b-a3b.md` line 129), in steps of 9.0%, 1.2% and 7.3%. "6 to 14%" is true of the empty-context numbers only (12.5%, 6.2%, 14.5%). The caption was corrected to "from an empty context", and that corrected chart is in the history of this branch.

It was then taken off the page, for these reasons:

- **The home page never makes its point.** The finding is the README's (line 30). The entry's own sentences are about the batch-size setting, the KV cache and the knobs. The design panel faulted another chart because it "makes no point from his copy", and its list of fixes said "keep one chart (prompt reading before and after) plus the numbers table" (`research/design-panel.md` in the redesign folder, "tells on bench").
- **Two of its four values repeat the table directly under it at another rounding.** 48.2 and 33.8 in the chart are the 48 and the 34 of the table's first and last rows (ledger lines 22 and 37). Only 42.1 and 39.5 were new.
- **Its bars shared a baseline and a unit with the first chart and not a scale.** The 48.2 bar was drawn longer than the 1,087 bar directly above it. Every value was printed, but a glance down the six bars compared them.
- **It cost 195 px on a phone.** At 390 px wide the Writing section started 2,324 px down the page before any chart, 2,579 px with both and 2,384 px with one. The panel listed "Writing starts at about 2,570px" among the failures of another direction ("glance on typeset").
- **More than the quant differs between its bars.** The runs keep 36, 37, 37 and 38 layers on the CPU, as the bigger files need (write-up line 130), and the Q4_K_M run used the `schedutil` governor while the other three used `performance`. The Q4_K_M run repeated under `performance` wrote 48.27 against 48.16 (ledger line 30), so the governor does not move the picture. The Q5 bar rests on the 37-layer run (42.13, line 33). The 38-layer Q5 run wrote 38.74 (line 34), which would make the step from Q5 to Q6 nothing; the write-up calls that row odd and names the 37-layer row as the reference (line 133).
- **Its labels cut a prefix.** Three of the four files are Unsloth's `UD-` builds (`UD-Q4_K_M`, `UD-Q5_K_XL`, `UD-Q6_K`); `Q8_0` is plain. The README writes "Q4_K_M" for the `UD-Q4_K_M` file (line 16), so the cut is his, but the bars compared builds of two kinds.

Whether the page wants it is his call. To put it back, revert the commit on this branch named "Home page: one chart under the batch-size sentence"; the recipe, its test and the corrected caption come back with it. The revert was tried in a scratch clone: it applies with no conflict, `--check` agrees with the benchmark repository, and the gate passes with both charts on the page. This report is not part of that commit, so this section would then need a hand edit.

### Other charts considered

- **A chart of the KV cache result.** The page's sentence names no metric (item 1 above), and the q8_0 runs give 18.5%, 21.9% and 22.2%, so two bars would have to pick one run or show the spread. This is also the chart the design panel rejected. The sentence stays; no chart.
- **A chart of the 35B model against the 125B model.** Different engines, different prompt lengths, and greedy decoding on one side (item 6). The table sets them side by side in his words. Bars would say the two are measured the same way.
- **Writing speed in the first chart.** It is 49.44 and 49.44. On the scale of the reading speeds both bars would be a few pixels long. The sentence above the chart says it.
- **A line or dot series.** The quant steps are four named settings, not points on a scale: a line across them would draw the steps as equal and the change as continuous. No other set in the data is both a real curve and something the page's text speaks about, so only the `bars` kind was built.
- **A chart of the knobs that did nothing.** Five near-equal bars carry no more than the sentence.
- **"about 450" and "about 1,090" as the values on the bars.** Those are the page's and the README's roundings, and the design panel praised a mock that printed them. They cannot be derived from the measured pair by a rule (444.61 does not round to 450; the run at 32 layers read 452.71, ledger line 6), so they would have to be typed. The chart prints 445 and 1,087, the write-up's rounding of the pair it names, under a sentence that says "about". Which pair he wants under his sentence is his call.
- **A legend, an axis, gridlines, hover.** One series, every value printed on its mark, and the site runs no scripts.

## How it is built

| File | What it does |
|---|---|
| `tools/chart_data.py` | The recipes. Reads the runs at the pinned commit with `git show`, writes `content/charts/` and seals each file |
| `content/charts/local-llm-benchmarks.yaml` | The chart data: caption, unit, rows, and for every value the file, line, run and key |
| `charts.py` | Checks the data and its seal at every build and works out where each mark goes |
| `templates/_chart.html` | The markup: a `figure`, its caption with the Data link, and the SVG with a title and a description |
| `static/site.css`, last block | The styles. Colours are the existing tokens: labels and values in the ink, captions and bars in `--soft` |
| `tests/test_charts.py` | The gate for all of it |

The generator stops, and writes nothing, when a value rounded as the page prints it is not printed that way on the line of the write-up the recipe names; when a quoted phrase is not on its line; or when a cell of the numbers table is not its run's value. So the page rounds no further than the write-up does.

The generator seals each file with a digest of what it wrote, and the build stops on a file that does not match its seal. A value changed by hand under a true source therefore stops the build where there is no clone to check it against. Before the seal, a typed 450.0 in place of 444.61 passed the gate on a machine with no clone.

To run the proof that the data file is what the script writes from the pinned commit:

```bash
git clone https://github.com/konradish/local-llm-benchmarks ../local-llm-benchmarks
uv run tools/chart_data.py --repo ../local-llm-benchmarks --check
uv run pytest tests/test_charts.py -rs
```

Without the clone that one test is skipped and says so; the rest of the gate needs nothing outside this repository.

The chart's "Data" link opens `data/hydra-ledger.jsonl` at the pinned commit.

### The drawing has no scale

The first version was one scaled picture laid out for a 390 px phone: on a 360 or 320 px phone its labels and values shrank to 14.7 and 12.9 px beside 16 px notes, and a reader's larger text size did not reach them. Now the text is the notes' text, every length that belongs to the text is in em, and only the bars are in percent of the width. A narrower column shortens the bars and nothing else. `bars()` in `charts.py` says how a bar is "a share of the width less so many em" with no script and no calc.

Measured on the page as `wrangler dev` serves it:

| Width, text size | Notes | Chart text | Bars | Scrolls sideways |
|---|---|---|---|---|
| 390 px, default | 16 px | 16 px | 93 and 228 px | no |
| 360 px, default | 16 px | 16 px | 81 and 198 px | no |
| 320 px, default | 16 px | 16 px | 65 and 158 px | no |
| 390 px, browser text at 24 px | 24 px | 24 px | 67 and 163 px | no |
| 320 px, browser text at 24 px | 24 px | 24 px | 38 and 93 px | no |
| 1280 px, default | 17.8 px | 17.8 px | 104 and 253 px | no |

Chromium, Firefox 153 and WebKit (Playwright's build) resolve the lengths to the same pixels at 390 and 320 px.

## Existing files changed

| File | Change |
|---|---|
| `build.py` | Two lines added: `import charts`, and one call that gives each Work entry its charts. Five lines that allowed the inset (`step`, `text_after`) became two |
| `templates/home.html` | One import; the inset's line removed; three lines that place the charts after the notes |
| `content/home.yaml` | The batch-size note is one `text` again; the inset's `step` and `text_after` are gone; a two-line comment says where the chart comes from |
| `static/site.css` | The three lines of the inset (`.step`) removed; one block of chart rules added at the end |
| `README.md`, `CLAUDE.md`, `AGENTS.md` | A short section, two lines and one sentence about the charts |

Not everything here is an addition. The inset of two numbers that the approved design had in this entry is gone from all four files: the chart takes its place.

## Size

| | Before | After |
|---|---|---|
| Home page HTML | 8,241 bytes | 9,136 bytes |
| Stylesheet | 12,448 bytes | 13,294 bytes |
| Fonts the home page loads | 98,208 bytes | 98,208 bytes |
| Total | 118,897 bytes | 120,638 bytes |
| Page height at 390 px wide | 3,243 px | 3,303 px |
| The entry at 390 px wide | 542 px | 602 px |
| Where Writing starts at 390 px wide | 2,324 px | 2,384 px |

The budget is 150,000 bytes. At 390 px wide the chart with its caption takes 123 px: the page is 3,180 px tall with the sentence whole and no chart. The inset took 63 px of the old page, so the page is 60 px taller than it was. With the browser's text set to 24 px the old page scrolled sideways at 390 px, because of the inset; this one does not.

## Known limits

- **The checks read numbers and phrases, not meaning.** The script and the build verify that every number in a caption sits inside a phrase found on a cited line of the repository. They cannot verify that the phrase describes the same measurement. "64K context" passed that check as a quoted phrase and still named the wrong condition over the second chart's bars. A caption needs a person, or a checker, to read it against the method.
- **The joining words in the caption are not his.** "by" and "on the" join his phrases.
- **The seal catches a slip, not a forgery.** Someone who changes a value and writes a new seal passes the build. The proof against the repository is `--check` and the test that runs it, and that test is skipped where there is no clone. A clone with the pinned commit sits beside the real repository (`~/src/local-llm-benchmarks`), so it runs there.
- The line numbers in the recipes are typed. They are checked against the text on those lines, so a newer commit that moves a sentence stops the script instead of citing the wrong line; someone then has to find the new line.
- The numbers table is checked, not generated. Its five cells are still typed in `content/home.yaml`.
- The bars are one neutral tone from the site's tokens. That is right for a single series whose labels carry the names; a chart with two series would need a second colour, and the site has none.
- The chart is one image to a screen reader, named by its description, which lists every label with its value; the caption is read before it as the figure's caption. Chromium gives the same words as the picture's name and as its description, so a screen reader that speaks both will say the values twice. Not tried with a screen reader.
- A mouse resting on the chart shows the caption as a tooltip, because the SVG keeps a title.
- Label widths are measured in Literata at build time. In a wider fallback face a long label can come within a few pixels of its bar.
- Not checked: a real phone, Safari on a phone, print, forced colours after the layout change.

## What the checkers found, and what changed

| Finding | What was done |
|---|---|
| The second chart's caption said "at 64K context" over bars written from an empty context | Caption corrected to "from an empty context"; the chart was then taken off the page (see Left out) |
| A wrong value under a true source passed the gate with no clone | Each chart file is sealed; the build stops on a file changed by hand |
| Chart text shrank on narrow phones and ignored a larger text size | The drawing has no scale; text is the notes' text everywhere |
| A screen reader heard each caption twice | The picture is named by its values |
| The focus ring on the Data link cut through the caption and the first bar | The ring is drawn round the word; the link keeps its 42 px tap height |
| Nothing on the page said what `-ub` is | The caption says "by micro-batch" |
| Two charts with one baseline and two scales; two Data links to one file; the card named two ways; values repeated at two roundings | Gone with the second chart |
| The report said "Nothing in the entry is unsupported" | Rewritten; items 1, 4, 7 and 9 extended and items 10 to 12 added from the checkers' reading of the data |
| The chart prints 445 and 1,087 under "about 450 to about 1,090" | Left as it is; his call (see Left out) |
| The README's row for `tools/` and the note at the top of `build.py` do not mention the charts | Not changed here: the other branch rewrote both places, so an edit would collide. They are in the follow-up patch that goes in with the merge |
