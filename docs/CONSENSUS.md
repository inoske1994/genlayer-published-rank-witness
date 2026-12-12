# Consensus

This document explains what validators check, why the rule is shaped this way, and what it cannot catch.

## One rule, on every write

The contract has a single write method. `record` fetches one JSON-stat document, checks its shape, turns every published value into an integer, ranks the countries, and stores twenty fields. The leader returns a JSON object. The validator repeats the entire computation from its own fetch and compares:

```python
return proposed == checked
```

That equality covers `year`, `geo`, `value_1e2`, `rank`, `countries`, `verdict`, `tied_codes`, `above_geo`, `above_value_1e2`, `gap_up_1e2`, `below_geo`, `below_value_1e2`, `gap_down_1e2`, `lowest_geo`, `lowest_1e2`, `highest_geo`, `highest_1e2`, `median_1e2`, `table_label` and `source`. No field is decided by the leader alone, and nothing is merged across nodes. State is written only after `run_nondet` returns, so a disagreement leaves no record behind.

The caller supplies a year and a country code, both validated before the non deterministic block runs, and the record key is built from them. Neither the comparison set nor the ordering comes from the caller or the leader.

## The comparison set is fixed by the publisher

Ranking is easy; deciding what is being ranked is the hard part. The contract keeps every entry whose code is exactly two letters. In this table that leaves the countries and drops the publisher's aggregates, which carry longer codes such as `EU27_2020` and `EA21`.

That rule is a rule, not a list, and the difference matters for review. A hard coded list of countries would need maintenance and would silently age. A rule can be read, tested and reasoned about, and both nodes apply the same one to the same response. Its weakness is worth stating plainly: a new aggregate with a two letter code would be counted, and any country that stops using a two letter code would be dropped. The country count in the record is what makes a change like that visible instead of silent.

Absent cells are excluded too, which means the comparison set for a given year is "entries with a two letter code and a published number". A country whose cell is missing is not ranked, and the stored count reflects that. The contract treats a missing value as no claim rather than as a zero.

## Ranking, ties, and the neighbours

The rank is competition ranking: one plus the number of countries strictly below. Equal values therefore share a rank, and the countries sharing it are listed in ascending order so the string itself is deterministic.

Neighbours are the nearest values strictly above and strictly below. When several countries sit at that nearest value, the alphabetically first code is reported, and the value and gap are identical for all of them, so the choice only affects which code is named. The extremes follow the same convention. The median is the value at index `(n - 1) // 2` of the ascending order, which is the middle value for an odd table and the lower middle for an even one.

Every one of those choices is made from a fully sorted list of `(value, code)` pairs, so none of them depends on the order the publisher happened to use in its category block. Two nodes that read the same table cannot disagree about the order, because the order is total.

## JSON-stat is a place where a quiet error hides

The table arrives as a flat dictionary keyed by position, with the position computed from the sizes of the dimensions. Reading the wrong position returns a real number belonging to a different country, and nothing about that number looks wrong.

The contract therefore checks the shape before it reads a value: dimensions and sizes must be the same length, the country dimension must exist, and every other dimension must have size one. The request pins the period, the sex, the age band and the unit, so those sizes are one; a reply that covered two years would have a size of two and is refused instead of being read with a shifted offset.

That check is the consensus relevant part of the parsing. A leader and a validator that both misread the offsets would agree with each other and both be wrong, which consensus cannot repair, so the guard exists to keep the misreading from happening at all rather than to detect it afterwards.

## No floats, and rounding once

The document is parsed with `json.loads(body, parse_float=str, parse_int=str)`, so every published value enters the contract as text. `_to_1e2` splits that text at the decimal point and returns an integer count of hundredths of a percentage point, rounding half up from up to six decimals. This was tested in a small throwaway contract on the network before the real one was written, because the entire integer story depends on it.

With integers, a comparison is a comparison, a gap is a subtraction, and the median is an index into a sorted list rather than an average of two middle values. Nothing in the record needs a tolerance, and nothing depends on the order in which additions happen.

## Determinism boundaries

| Value | Deterministic | Under consensus |
| --- | --- | --- |
| the JSON-stat response | no | yes, through equality of every derived field |
| the comparison set | yes, four shape checks and the two letter rule | yes |
| each value in hundredths | yes, integer conversion with one rounding rule | yes |
| the ordering | yes, a total sort on value then code | yes |
| `rank` and `countries` | yes, counting | yes |
| `tied_codes` | yes, ascending join of the tied codes | yes |
| the neighbours, gaps, extremes and median | yes, after the sort | yes |
| `verdict` | yes, from whether the tied list is empty | yes |
| caller inputs | yes, validated before any fetch | yes, part of the record key |

## What this rule stops

| Attempted by a leader | Stopped by |
| --- | --- |
| Move the country up or down the table | the rank is recomputed from the whole table, not adjusted |
| Drop an inconvenient country from the set | the country count and the extremes are compared |
| Invent a tie or hide one | the tied list and the verdict are compared |
| Report a different set size for the year | `countries`, both extremes and the median are compared |
| Read a different year than the one asked for | the year is an input and the source string records it |
| Hide the nearest neighbour | both neighbours with their values and gaps are compared |
| Report a median that suits the story | the median is recomputed from the sorted values |
| Return a record from an earlier call | every field is recomputed from a fresh fetch |
| Write anything when validators disagree | state is written only after `run_nondet` returns |

## What it cannot catch

One publisher is trusted. Every node reads Eurostat. If that host served a wrong table consistently, the record would preserve the wrong ranking faithfully, and consensus adds no protection, because consensus here means agreement on what the publisher said. A second official table covering the same countries would close that gap and is not implemented.

Revisions are invisible. Statistical offices revise annual figures, and the contract has no recheck method, so a record describes the table as it stood when the transaction ran. A later revision of the same year would produce a different record under a different key only if the caller asked again.

Absent countries are invisible as absences. Exclusion changes the set quietly; the count makes the change detectable in comparison with another year, but the record does not name who is missing.

The two letter rule is not a list. It matches this table today. A new two letter aggregate would be counted as a country, and the record would not flag it, because the contract has no notion of what a country is beyond the length of its code.

Tie conventions are conventions. Shared ranks, the alphabetically first neighbour and the lower middle median are all deterministic and all agreed by every node, and none of them is a fact the publisher states. A reader who needs every tied country or the upper middle median has to go to the table.

One indicator is covered. The dataset, the sex, the age band and the unit are fixed in the URL, so the contract ranks unemployment for the total population aged 15 to 74. It is not a general ranking engine, and adding a dimension would change what the record means.

The rank is not a judgement. It says where a published number sits among published numbers for the same year and definition. Whether that position matters, and whether the year was chosen to flatter someone, is outside the contract, though the year is in the key and the count is in the record.

Host trust rests on TLS. The response is not signed and the contract checks no signature. The source string records which table was read, not that a particular server answered.

## Why exact equality and not a tolerance

Every value in the comparison is an integer or a string that both nodes derive from the same document, so a tolerance would only allow the leader to be approximately right. A rank is the least tolerant number in the contract: being one position off is not a rounding error, it is a different claim. Equality on the whole object keeps the record reproducible from the reply by anyone who fetches it again.

## A note on a mistake the tests caught

The first version of the tests asserted that a country at 4.00 shared a rank with three countries at 3.40, and that the rank was 4. The contract said 6, and the contract was right: the tied group was below the country, not around it. The test was corrected to the rule rather than the rule being bent to the test, and the case is now one of the tests that would fail if the ranking were ever loosened.
