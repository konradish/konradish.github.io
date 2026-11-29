# The benchmarks entry on the home page: what the data says

The "Local LLM benchmarks" entry on the home page states results from [konradish/local-llm-benchmarks](https://github.com/konradish/local-llm-benchmarks). This report lists the measurement behind each sentence of the entry, and the places where the page text and the data differ. It is the groundwork for small charts under the entry, so that every number on them can name its source. The data is read at one commit:

`cc15dd6a04ea50d4d281d40948f6a3e56da4edbb`

Paths below are in the benchmark repository at that commit unless they start with `content/`.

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
2. **"one batch-size setting" is the micro-batch, and the faster run was given two flags.** The repository calls it the micro-batch, `-ub` (`README.md` line 27). The faster run's flags are `-b 4096 -ub 2048` (ledger line 9); the slower run has neither flag (line 7). Three runs hold `-b 4096` while `-ub` changes, at 34 or 35 layers on the CPU, and reading follows `-ub`: 690.47 at 1024, 843.61 at 1536, 1,054.46 at 2048 (ledger lines 17, 16 and 13). So the data bears the README out. The chart labels the bars `-ub 512` and `-ub 2048`, as the README does.
3. **"about 450 to about 1,090" is the README's rounding of 444.61 and 1,086.91.** `README.md` line 27 against ledger lines 7 and 9. The chart prints 445 and 1,087, which is how the write-up prints the same pair (`results/hydra-rtx2080-35b-a3b.md` line 35).
4. **"no loss in writing speed" holds from an empty context.** 49.44 and 49.44 (ledger lines 7 and 9, `tg128`). With 8,192 tokens already in the context the same two runs wrote 47.31 and 46.21 (`tg128_d8192`). The write-up prints both in its table (`results/hydra-rtx2080-35b-a3b.md` lines 28 and 30) and says the change "costs essentially nothing on writing" (line 23).
5. **"35B model at 64K context: writes 48" is writing from an empty context.** `content/home.yaml` line 56 against ledger line 22. The 48.16 is `tg128`, in the setup that fits a 64K context. With 65,000 tokens in that context the same run wrote 38.11 (`tg64_d65000`). The README row says both: "48.2" and "38.1 write with 65,000 tokens already in the context" (`README.md` line 16).
6. **The 125B numbers are greedy decoding on another engine.** `content/home.yaml` line 57 against `results/hydra-rtx2080-flash-next-125b.md` lines 9, 13 and 19. 39.2 is "Write (short chat)" and 459.9 is "Read (12.5K prompt)", on the Strata engine through a server. The write-up says sampling makes writing about 8% lower and "Real use is the sampled number". The 35B rows come from `llama-bench`. The page puts the two in one table, as the README does.
7. **"highest quant that fits (Q8_0)" follows the README; the write-up names two.** `content/home.yaml` line 58 and `README.md` line 18 say Q8_0. `results/hydra-rtx2080-35b-a3b.md` line 101 says "The highest quants that fit are Q8_0 (34.4 GiB) and Unsloth's UD-Q8_K_XL (35.8 GiB)", and the larger file ran with a 64K context at 39 layers on the CPU (ledger line 40, 33.6 writing).
8. **The table leaves the Q8_0 reading speed blank.** The data has it: 711.7 (ledger line 37, `pp4096`; `README.md` line 18 prints 712).
9. **"did nothing" is "did almost nothing" in the README.** `content/home.yaml` line 48 against `README.md` line 29. For the two knobs the page names, the README says "no difference".
