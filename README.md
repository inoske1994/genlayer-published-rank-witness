# PublishedRankWitness

A GenLayer Intelligent Contract that records where one country sits in a published statistical table: its value, its rank, how many countries were ranked against it, who sits immediately above and below with the gap to each, and the extremes and median of the whole table. All of it in hundredths of a percentage point.

## What it records

A `record` fixes a year and a two letter country code, then reads the official annual unemployment table for that year:

```json
{
  "id": "1",
  "record_key": "2024|DE",
  "rank": {
    "year": 2024,
    "geo": "DE",
    "value_1e2": 350,
    "rank": 4,
    "countries": 35,
    "verdict": "SHARED_RANK",
    "tied_codes": "IS",
    "above_geo": "NL",
    "above_value_1e2": 370,
    "gap_up_1e2": 20,
    "below_geo": "MT",
    "below_value_1e2": 310,
    "gap_down_1e2": 40,
    "lowest_geo": "CZ",
    "lowest_1e2": 260,
    "highest_geo": "BA",
    "highest_1e2": 1260,
    "median_1e2": 570,
    "table_label": "Unemployment by sex and age - annual data",
    "source": "eurostat:une_rt_a:2024:unemployment_rate_pc_act"
  }
}
```

Every value is stored in hundredths of a percentage point, so `350` is 3.50 percent and `gap_up_1e2` of `20` is a fifth of a point.

| Method | Question it answers | Outcomes |
| --- | --- | --- |
| `record(year, geo)` | Where does this country sit in the published table for this year? | `SHARED_RANK` or `ALONE_AT_RANK` |
| `get_record(record_id)` | What was stored for this record? | the JSON above, or `{}` |
| `count()` | How many records exist? | a number |
| `get_key(position)` | Which country and year sit at this position? | a key such as `2024\|DE`, or an empty string |

## Why the comparison set is the interesting part

A rank is a statement about a set, and the set is where the argument hides. "Unemployment fell to the fourth lowest in Europe" can be made or unmade by deciding which countries count, by dropping the small ones, or by comparing against a different year than the one named in the sentence.

This contract does not accept a comparison set from the caller. It takes the publisher's table for the named year and keeps every entry whose code is exactly two letters. That single rule excludes the publisher's own aggregates, which carry longer codes such as `EU27_2020` and `EA21`, and it is checkable by anyone reading the record: 35 entries in 2024, not 37.

The number of countries is stored next to the rank for the same reason. In 2024 Germany ranked 4 of 35 and in 2019 it ranked 2 of 34. The rank changed partly because the value changed and partly because the set changed size, and a record that stored only the rank would hide the second half of that story.

Ties are common in a table rounded to one decimal place, so the rule is part of the record rather than an implementation detail. Equal values share a rank, which is the usual competition ranking, the codes sharing the rank are listed in the record, and the verdict says whether the rank is shared. In the record above Germany is tied with Iceland and shares rank 4; in a year where nothing ties, the verdict is `ALONE_AT_RANK` and the tied list is empty.

Nothing is asked of the caller except which year and which country, so there is no threshold to tune and no target to hit. The record also carries the extremes and the median of the table, which is what lets a reader see whether a rank of 4 out of 35 is a crowded top or an isolated one.

## Consensus design

There is no language model in this contract. The only non deterministic step is one HTTP fetch of a small JSON document, and everything after it is parsing and integer arithmetic.

`record` runs inside `gl.vm.run_nondet`. The leader fetches the table, checks its shape, ranks the countries, and returns a JSON object. The validator fetches the same table itself, repeats the whole computation, and accepts only on full equality:

```python
def validator_fn(leaders_res) -> bool:
    if not isinstance(leaders_res, gl.vm.Return):
        return False
    try:
        proposed = json.loads(leaders_res.calldata)
        checked = json.loads(leader_fn())
    except Exception:
        return False
    if not isinstance(proposed, dict):
        return False
    return proposed == checked
```

Every field is inside that comparison: both inputs, the value, the rank, the country count, the verdict, the tied list, all four neighbour values and gaps, both extremes, the median, the table label and the source name. No field is decided by the leader alone.

The table arrives as JSON-stat, which packs a table into a flat dictionary whose keys are positions computed from the dimension sizes. That layout is a good place for a quiet mistake, so the contract checks it before reading anything: dimensions and sizes must have the same length, the country dimension must be present, and every other dimension must have size one, which is true because the request pins the period, the sex, the age band and the unit. A reply that covered two years would be refused rather than silently read in the wrong order.

Values arrive as numbers and would become floats, so the document is parsed with `json.loads(body, parse_float=str, parse_int=str)` and every value enters the contract as text. `_to_1e2` then splits that text at the decimal point and builds an integer in hundredths, rounding half up from up to six decimals. No float is created anywhere, so the ranking is a comparison of integers and the mean position of the median is an index rather than an average.

The contract refuses to write in seventeen named cases: a reply that is not readable JSON, a reply that is not a JSON object, a reply that does not look like a published table, a reply without a dimension block, a reply without a country dimension, a reply whose dimensions and sizes disagree, a reply that covers more than the requested period, a reply without a country list, a reply without values, a reply holding more values than this contract ranks, a published value that is not a plain decimal, a table with fewer than five countries, a table without a value for the requested country, a year outside 1990 to 2100, a country code that is not two uppercase letters, a country and year that were already recorded, and a data host answering with an error status.

## Live runs on Studionet

Chain `61999`, contract [`0x9416B09225CC8F4023A107b300cF52F14165C5b8`](https://explorer-studio.genlayer.com/address/0x9416B09225CC8F4023A107b300cF52F14165C5b8), deployer `0x264465Ee4bCe6E6ba6be6c976dE8CfccA2148B09`. Every call used 0 GEN in execution mode `Normal (Full Consensus)`.

| Step | Transaction | Consensus | Result |
| --- | --- | --- | --- |
| Deploy | [`0x5b53b858...12958d9de`](https://explorer-studio.genlayer.com/tx/0x5b53b858b1bf85a11799afec955ef487c5f14f1408b2aab213c77e812958d9de) | Finalized, 4 of 5 agree, none against | contract created |
| `record` 2024, `DE` | [`0xc9ba24e9...938f578b20d`](https://explorer-studio.genlayer.com/tx/0xc9ba24e940699e0a1427a1f97729ee49bf9da15b832e37bc9f882938f578b20d) | Finalized, 3 of 5 agree, none against | record `1`, rank 4 of 35, `SHARED_RANK` with `IS` |
| `record` 2024, `CZ` | [`0x99d38df2...11d2d234ec40`](https://explorer-studio.genlayer.com/tx/0x99d38df268a1ca438fb06a1c909ae6ae99623a30ada6b8beaed711d2d234ec40) | Finalized, 3 of 5 agree, none against | record `2`, rank 1 of 35, `ALONE_AT_RANK`, no country below |
| `record` 2019, `DE` | [`0x5df0e885...7307e8be08`](https://explorer-studio.genlayer.com/tx/0x5df0e885d87d3101f29d4932c01bb22ffd6fe2c8b030c42fa483a57307e8be08) | Finalized, 3 of 5 agree, none against | record `3`, rank 2 of 34, `ALONE_AT_RANK` |

The second record is the edge case that a naive implementation gets wrong. The Czech Republic has the lowest published value, so there is no country below it. The record stores an empty string and a zero rather than a neighbour that does not exist, and the gap down is zero. A reader can tell the difference between a real neighbour at zero and no neighbour at all because the code is empty.

The first and third records are the same country in two years, and the pair is the reason the country count is stored. The value moved from 2.90 to 3.50 and the rank moved from 2 to 4, but the table also grew from 34 to 35 entries, and the median moved from 5.50 to 5.70. A sentence about the rank alone would have been true and incomplete.

## Deploy and call

1. In [Studio](https://studio.genlayer.com), paste `contracts/published_rank_witness.py` and deploy with `Normal (Full Consensus)`.
2. Call `record` with `2024` and `DE`. It returns `1` after roughly 20 to 60 seconds.
3. Call `record` with `2024` and `CZ`. It returns `2` and shows the bottom edge case.
4. Read `get_record("1")`, `count()`, or `get_key(0)`.

| Argument | Rule |
| --- | --- |
| `year` | A whole number from 1990 to 2100. It selects which year of the table is read |
| `geo` | Exactly two uppercase letters, for example `DE`. Aggregates such as `EU27_2020` and `EA21` are refused as targets and excluded from the ranking |

The dataset itself is fixed: annual unemployment rate, total sex, age 15 to 74, percentage of the active population. Fixing it in the contract is deliberate. A contract that let the caller name the dataset would be a thin wrapper around a public API, and the interesting promise here is about a specific published table being ranked the same way by every node.

## Tests

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests/direct -q
```

25 direct mode tests, all passing on the code that is deployed. They cover the full record of a middle country, the lowest country with no neighbour below, the highest country with no neighbour above, a shared rank with two tied codes listed, an alone rank, the exclusion of publisher aggregates, a country missing from the table, a table that is too short, a reply covering two periods, an error status, a reply that is not JSON, a reply without values, a reply without the country dimension, a malformed value, a value with too many decimals, the year range, three country code validations, duplicate rejection, two years of the same country, a whole number printed without a fraction, and the three views.

One expectation was wrong when the tests were first written, and the contract was right. I had assumed three countries tied at 3.40 meant the middle one shared a rank with them; in fact a country at 4.00 is not part of that group, and the rank is 6 because five countries sit below it. The test was corrected to the ranking rule rather than the rule being bent to the test.

Direct mode replaces the data host with a captured JSON-stat body. It proves the parsing, the ranking and the validator rule, not that five validators agree. The live table above is the evidence for the network side.

## What this does not prove

- The contract reads one publisher. If Eurostat serves a wrong table to every validator, the record preserves the wrong ranking faithfully. A second official table covering the same countries would close that gap and is not implemented.
- The comparison set is "entries with a two letter code", which is a rule rather than a list. It matches the country entries in this table today; a new aggregate code of two letters would be counted, and a country code that was not two letters would be dropped.
- A missing value is not the same as a low value. A country whose cell is absent for a year is excluded from the ranking, which quietly changes the set for that year. The count of countries is stored so the change is visible, but the absent country is not named in the record.
- The rank is only as good as the revision. Statistical offices revise annual figures, and nothing here detects a change to a table after a record was written.
- One indicator, one unit, one demographic definition. The contract does not compare unemployment across different age bands or sexes, and the age and sex are pinned in the URL rather than being arguments.
- The median is the lower middle value when the count is even, and that choice is not stored as a field. The number itself is in the record and the rule is in the source and in the tests.
- Ties are resolved for the neighbours by taking the alphabetically first code at the nearest value. That is deterministic and applied by every node, but it is a convention rather than a fact about the table.
- It is not an index and not a score. The record is a position in a published table, and any weighting or adjustment is left to whatever reads it.
- The table is free to read and needs no key, so access is not the risk. The risk this design addresses is a rank claim whose comparison set cannot be inspected, and that is all it addresses.

More detail, including what the consensus rule cannot catch, is in [docs/CONSENSUS.md](docs/CONSENSUS.md).

## Layout

```
contracts/published_rank_witness.py   the contract, one file, only json imported
tests/direct/                         25 direct mode tests
docs/CONSENSUS.md                     consensus rule, threat table, and its limits
requirements-dev.txt                  pinned test toolchain
```

## Data

The source is Eurostat at `ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_a`, the dataset `une_rt_a`, read with `format=JSON`, `lang=EN`, `sex=T`, `age=Y15-74`, `unit=PC_ACT` and `time=<year>`. The reply is JSON-stat: a `dimension` block giving the country codes and their positions, a `size` vector, and a `value` dictionary keyed by the flattened position. The 2024 table holds 37 entries, of which 35 are countries. The API is free to read and needs no key.

MIT licensed.
