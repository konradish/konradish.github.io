# Charts on the home page: what the data says

The "Local LLM benchmarks" entry on the home page now has two small charts under its sentence about the batch-size result. Every number on them is read from [konradish/local-llm-benchmarks](https://github.com/konradish/local-llm-benchmarks) at one commit:

`cc15dd6a04ea50d4d281d40948f6a3e56da4edbb`

This report lists the measurement behind each sentence of the entry, the places where the home page text and the data differ, what was drawn and what was left out. Paths below are in the benchmark repository at that commit unless they start with `content/`, `templates/`, `static/`, `tests/` or `tools/`.

The words of the entry were not changed. The one edit to them is that the batch-size sentence is one sentence again; the page had cut it into three pieces around an inset grid of numbers.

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

Every number in the entry is in the data, at the README's rounding or rounded to a whole number. Nothing in the entry is unsupported.

## Where the home page and the data differ

None of these is a wrong number. Each is a place where the page says less than the data, or says it another way. The page text is left as it is.

1. **"by 20%" names no metric.** `content/home.yaml` line 47 says an f16 KV cache "beat q8_0 by 20% at 64K context". The data names the metric: writing speed with 65,000 tokens already in the context (`tg64_d65000`; `methodology.md` line 12). Prompt reading and writing from an empty context were about the same with either cache (ledger lines 14 and 22: 1,036.97 and 1,039.83 reading, 47.57 and 48.16 writing). The 20% is the README's figure (`README.md` line 28). The single runs give 18.5% against line 14 and 22.2% against line 24; these one-repetition numbers repeat to about 1 token/s (`methodology.md` line 23).
2. **"one batch-size setting" is the micro-batch, and the faster run was given two flags.** The repository calls it the micro-batch, `-ub` (`README.md` line 27). The faster run's flags are `-b 4096 -ub 2048` (ledger line 9); the slower run has neither flag (line 7). Three runs hold `-b 4096` while `-ub` changes, at 34 or 35 layers on the CPU, and reading follows `-ub`: 690.47 at 1024, 843.61 at 1536, 1,054.46 at 2048 (ledger lines 17, 16 and 13). So the data bears the README out. The charts label the bars `-ub 512` and `-ub 2048`, as the README does.
3. **"about 450 to about 1,090" is the README's rounding of 444.61 and 1,086.91.** `README.md` line 27 against ledger lines 7 and 9. The chart prints 445 and 1,087, which is how the write-up prints the same pair (`results/hydra-rtx2080-35b-a3b.md` line 35).
4. **"no loss in writing speed" holds from an empty context.** 49.44 and 49.44 (ledger lines 7 and 9, `tg128`). With 8,192 tokens already in the context the same two runs wrote 47.31 and 46.21 (`tg128_d8192`). The write-up prints both in its table (`results/hydra-rtx2080-35b-a3b.md` lines 28 and 30) and says the change "costs essentially nothing on writing" (line 23).
5. **"35B model at 64K context: writes 48" is writing from an empty context.** `content/home.yaml` line 56 against ledger line 22. The 48.16 is `tg128`, in the setup that fits a 64K context. With 65,000 tokens in that context the same run wrote 38.11 (`tg64_d65000`). The README row says both: "48.2" and "38.1 write with 65,000 tokens already in the context" (`README.md` line 16).
6. **The 125B numbers are greedy decoding on another engine.** `content/home.yaml` line 57 against `results/hydra-rtx2080-flash-next-125b.md` lines 9, 13 and 19. 39.2 is "Write (short chat)" and 459.9 is "Read (12.5K prompt)", on the Strata engine through a server. The write-up says sampling makes writing about 8% lower and "Real use is the sampled number". The 35B rows come from `llama-bench`. The page puts the two in one table, as the README does.
7. **"highest quant that fits (Q8_0)" follows the README; the write-up names two.** `content/home.yaml` line 58 and `README.md` line 18 say Q8_0. `results/hydra-rtx2080-35b-a3b.md` line 101 says "The highest quants that fit are Q8_0 (34.4 GiB) and Unsloth's UD-Q8_K_XL (35.8 GiB)", and the larger file ran with a 64K context at 39 layers on the CPU (ledger line 40, 33.6 writing).
8. **The table leaves the Q8_0 reading speed blank.** The data has it: 711.7 (ledger line 37, `pp4096`; `README.md` line 18 prints 712).
9. **"did nothing" is "did almost nothing" in the README.** `content/home.yaml` line 48 against `README.md` line 29. For the two knobs the page names, the README says "no difference".

## What was drawn

Both charts are horizontal bars from one baseline, one colour, the value printed at the tip of each bar, no axis, no grid and no box. The charts of an entry share one label column, so all their bars start on one line. Bars suit a few values of one metric, and that is what both sets are. The bar lengths come from the unrounded values.

### 1. Prompt reading

Caption: "Prompt reading, tokens/s. The 35B model on the RTX 2080 8 GB."

| Label | Printed | Value | Source |
|---|---|---|---|
| `-ub 512` | 445 | 444.61 | `data/hydra-ledger.jsonl` line 7, run `N33-ub512`, `result.pp4096[0]` |
| `-ub 2048` | 1,087 | 1,086.91 | `data/hydra-ledger.jsonl` line 9, run `U-n33-ub2048`, `result.pp4096[0]` |

This is the pair the write-up names: "Pair at the same layer count: `N33-ub512` to `U-n33-ub2048`: read 445 to 1,087" (`results/hydra-rtx2080-35b-a3b.md` line 35). The first run has no `-ub` flag, so it ran at the default, which the repository gives as 512 (`README.md` line 27; `scripts/make_table.py` line 43).

### 2. Write speed at each quant

Caption: "Each step up in quant costs 6 to 14% of write speed. Tokens/s from an empty context for the 35B model on the 8 GB card." The first sentence is `README.md` line 30, whole.

The bars are `tg128`: writing 128 tokens from an empty context (`methodology.md` line 10). An earlier caption said "at 64K context". That named another measurement of the same four runs: with 65,000 tokens in the context they wrote 38.1, 34.7, 34.3 and 31.8 (`results/hydra-rtx2080-35b-a3b.md` line 129), and the steps there are 9.0%, 1.2% and 7.3%, so "6 to 14%" is true of the empty-context numbers only (12.5%, 6.2%, 14.5%).

| Label | Printed | Value | Source |
|---|---|---|---|
| Q4_K_M | 48.2 | 48.16 | `data/hydra-ledger.jsonl` line 22, run `C64-n36-ub2048-kvf16`, `result.tg128[0]` |
| Q5_K_XL | 42.1 | 42.13 | line 33, run `C64-Q5XL-n37`, `result.tg128[0]` |
| Q6_K | 39.5 | 39.51 | line 35, run `C64-Q6K-n37`, `result.tg128[0]` |
| Q8_0 | 33.8 | 33.79 | line 37, run `C64-Q80-n38`, `result.tg128[0]` |

These are the four runs the write-up lines up: "48.2 (Q4_K_M) to 42.1 (Q5) to 39.5 (Q6) to 33.8 (Q8_0)" (`results/hydra-rtx2080-35b-a3b.md` line 129), the best fitting split of each quant (line 103). The first and last are the two 35B rows of the numbers table under the chart, which rounds them to 48 and 34.

The labels are the quant in each run's file name, with Unsloth's `UD-` prefix cut, as the README writes them (`README.md` line 16 calls the `UD-Q4_K_M` file "Q4_K_M").

### Words and numbers in the captions

Each phrase is quoted from a line of the repository, and the script checks it is there:

| Phrase | Line |
|---|---|
| "Prompt reading", "tokens/s", "the 35B model", "-ub 2048", "512" | `README.md` line 27 |
| "RTX 2080 8 GB" | `README.md` line 5 |
| "Each step up in quant costs 6 to 14% of write speed" | `README.md` line 30 |
| "from an empty context" | `methodology.md` line 10 |
| "8 GB card" | `README.md` line 31 |
| "Q4_K_M", "Q5_K_XL", "Q6_K", "Q8_0" | `methodology.md` lines 36 to 39 |

The joining words are not quoted: "The", "on the", "for".

### The numbers table

The table under the charts is kept as it was. It is his text and stays typed in `content/home.yaml`. `content/charts/local-llm-benchmarks.yaml` now records the run behind each of its five cells (the last three rows of the first table in this report), and the gate fails if a cell stops matching.

## Left out, and why

- **A chart of the KV cache result.** The page's sentence names no metric (item 1 above), and the two q8_0 runs give 18.5% and 22.2%, so two bars would have to pick one run or show the spread. The sentence stays; no chart.
- **A chart of the 35B model against the 125B model.** Different engines, and greedy decoding on one side (item 6). The table sets them side by side in his words. Bars would say the two are measured the same way.
- **Writing speed in the first chart.** It is 49.44 and 49.44. On the scale of the reading speeds both bars would be a few pixels long. The sentence above the chart says it.
- **A line or dot series.** The quant steps are four named settings, not points on a scale: a line across them would draw the steps as equal and the change as continuous. Bars from zero show the 30% honestly. No other set in the data is both a real curve and something the page's text speaks about, so only the `bars` kind was built.
- **A chart of the knobs that did nothing.** Five near-equal bars carry no more than the sentence.
- **A legend, an axis, gridlines, hover.** One series, every value printed on its mark, and the site runs no scripts.

## How it is built

| File | What it does |
|---|---|
| `tools/chart_data.py` | The recipes. Reads the runs at the pinned commit with `git show` and writes `content/charts/` |
| `content/charts/local-llm-benchmarks.yaml` | The chart data: caption, unit, rows, and for every value the file, line, run and key |
| `charts.py` | Checks the data at every build and works out where each mark goes |
| `templates/_chart.html` | The markup: a `figure`, its caption with the Data link, and the SVG with a title and a description |
| `static/site.css`, last block | The styles. Colours are the existing tokens: labels and values in the ink, captions and bars in `--soft` |
| `tests/test_charts.py` | The gate for all of it |

The generator stops, and writes nothing, when a value rounded as the page prints it is not printed that way on the line of the write-up the recipe names; when a quoted phrase is not on its line; or when a cell of the numbers table is not its run's value. So the page rounds no further than the write-up does.

To run the proof that the data file is what the script writes from the pinned commit:

```bash
git clone https://github.com/konradish/local-llm-benchmarks ../local-llm-benchmarks
uv run tools/chart_data.py --repo ../local-llm-benchmarks --check
uv run pytest tests/test_charts.py -rs
```

Without the clone that one test is skipped and says so; the rest of the gate needs nothing outside this repository.

Each chart's "Data" link opens `data/hydra-ledger.jsonl` at the pinned commit.

## Existing files changed

| File | Change |
|---|---|
| `build.py` | Two lines added: `import charts`, and one call that gives each Work entry its charts. Five lines that allowed the inset (`step`, `text_after`) became two |
| `templates/home.html` | One import; the inset's line removed; three lines that place the charts after the notes |
| `content/home.yaml` | The batch-size note is one `text` again; the inset's `step` and `text_after` are gone; a two-line comment says where the charts come from |
| `static/site.css` | The three lines of the inset (`.step`) removed; one block of chart rules added at the end |
| `README.md`, `CLAUDE.md`, `AGENTS.md` | A short section, two lines and one sentence about the charts |

## Size

| | Before | After |
|---|---|---|
| Home page HTML | 8,241 bytes | 10,371 bytes |
| Stylesheet | 12,448 bytes | 13,102 bytes |
| Fonts the home page loads | 98,208 bytes | 98,208 bytes |
| Total | 118,897 bytes | 121,681 bytes |
| Page height at 390 px wide | 3,243 px | 3,498 px |

The budget is 150,000 bytes. At 390 px wide the two charts with their captions take 318 px: the page is 3,180 px tall with the sentence whole and no charts. The inset took 63 px of the old page, so the page is 255 px taller than it was.

## Known limits

- The line numbers in the recipes are typed. They are checked against the text on those lines, so a newer commit that moves a sentence stops the script instead of citing the wrong line; someone then has to find the new line.
- The numbers table is checked, not generated. Its five cells are still typed in `content/home.yaml`.
- The bars are one neutral tone from the site's tokens. That is right for a single series whose labels carry the names; a chart with two series would need a second colour, and the site has none.
- The chart is one image to a screen reader, with the caption as its title and every label and value in its description. The caption is therefore read twice.
- Label widths are measured in Literata at build time. In a wider fallback face a long label can come within a few pixels of its bar.
