# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""PublishedRankWitness: where one country sits in a published table.

A rank is a claim about a comparison set, and the comparison set is where the
argument usually hides. "Unemployment fell to the fourth lowest in Europe" can
be made or unmade by choosing which countries count, by leaving out the small
ones, or by using a different year for each side of the sentence.

This contract fixes the comparison set by taking it from the publisher. The
caller supplies only a year and a country code. The contract reads the official
annual unemployment table for that year, keeps every entry whose code is two
letters, which excludes the publisher's own aggregates such as EU27_2020 and
EA21, and then records the country's value, its rank, how many countries were
ranked, who sits immediately above and below, the gap to each of them, and the
extremes and median of the whole table.

Ties are common in a table rounded to one decimal, so the tie rule is part of
the record: equal values share a rank, the codes sharing it are listed, and the
verdict says whether the rank was shared.

Every stored number is an integer in hundredths of a percentage point.
Validators re-read the same table and must reproduce every field.
"""

from genlayer import *
import json

ENDPOINT = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_a"
    "?format=JSON&lang=EN&sex=T&age=Y15-74&unit=PC_ACT&time={year}"
)
SOURCE_PREFIX = "eurostat:une_rt_a:"
FIRST_YEAR = 1990
LAST_YEAR = 2100
MIN_COUNTRIES = 5
MAX_VALUES = 200
MAX_READ_DIGITS = 6
MAX_FRACTION_DIGITS = 2


def _is_year(value: int) -> bool:
    return value >= FIRST_YEAR and value <= LAST_YEAR


def _is_country_code(value: str) -> bool:
    if len(value) != 2:
        return False
    return value.isalpha() and value.upper() == value


def _to_1e2(value: str) -> int:
    """Turn a published rate such as 5.7 into the integer 570.

    The table prints one decimal, so a hundredth of a percentage point is the
    unit and the conversion is exact. Up to six decimals are read and rounded
    half up to two, which keeps an unexpected extra digit from breaking a call.
    """
    text = value.strip()
    if len(text) < 1 or len(text) > 15:
        raise gl.vm.UserError("a published value is not a plain decimal: " + text)
    parts = text.split(".")
    if len(parts) > 2:
        raise gl.vm.UserError("a published value has more than one decimal point: " + text)
    whole = parts[0]
    if len(whole) < 1 or not whole.isdigit():
        raise gl.vm.UserError("a published value has no integer part: " + text)
    fraction = ""
    if len(parts) == 2:
        fraction = parts[1]
        if len(fraction) < 1 or len(fraction) > MAX_READ_DIGITS or not fraction.isdigit():
            raise gl.vm.UserError("a published value has an unusable fraction: " + text)
    padding = fraction + "000000"
    read = int(whole) * 1000000 + int(padding[0:MAX_READ_DIGITS])
    return (read + 5000) // 10000


def _url(year: int) -> str:
    return ENDPOINT.replace("{year}", str(year))


def _table(body: str, year: int, geo: str) -> dict:
    try:
        data = json.loads(body, parse_float=str, parse_int=str)
    except Exception:
        raise gl.vm.UserError("the reply is not readable json")
    if not isinstance(data, dict):
        raise gl.vm.UserError("the reply is not a json object")
    if "id" not in data or "size" not in data or "value" not in data:
        raise gl.vm.UserError("the reply does not look like a published table")
    if "dimension" not in data:
        raise gl.vm.UserError("the reply has no dimension block")
    dimensions = data["dimension"]
    if not isinstance(dimensions, dict) or "geo" not in dimensions:
        raise gl.vm.UserError("the reply has no country dimension")

    ids = data["id"]
    sizes = data["size"]
    if not isinstance(ids, list) or not isinstance(sizes, list) or len(ids) != len(sizes):
        raise gl.vm.UserError("the reply has an unexpected table shape")

    geo_position = -1
    index = 0
    while index < len(ids):
        if ids[index] == "geo":
            geo_position = index
        index = index + 1
    if geo_position < 0:
        raise gl.vm.UserError("the reply has no country dimension")

    index = 0
    while index < len(sizes):
        size = int(sizes[index])
        if index != geo_position and size != 1:
            raise gl.vm.UserError("the reply covers more than the requested period")
        if size < 1:
            raise gl.vm.UserError("the reply has an unexpected table shape")
        index = index + 1

    stride = 1
    index = geo_position + 1
    while index < len(sizes):
        stride = stride * int(sizes[index])
        index = index + 1

    category = dimensions["geo"]
    if not isinstance(category, dict) or "category" not in category:
        raise gl.vm.UserError("the reply has no country list")
    listing = category["category"]
    if not isinstance(listing, dict) or "index" not in listing:
        raise gl.vm.UserError("the reply has no country list")
    positions = listing["index"]
    if not isinstance(positions, dict):
        raise gl.vm.UserError("the reply has no country list")

    values = data["value"]
    if not isinstance(values, dict):
        raise gl.vm.UserError("the reply has no values")
    if len(values) > MAX_VALUES:
        raise gl.vm.UserError("the reply holds more values than this contract ranks")

    table = {}
    for code in positions:
        if not _is_country_code(code):
            continue
        key = str(int(positions[code]) * stride)
        if key not in values:
            continue
        table[code] = _to_1e2(str(values[key]))

    if len(table) < MIN_COUNTRIES:
        raise gl.vm.UserError(
            "the table has only " + str(len(table)) + " countries, which is too few to rank"
        )
    if geo not in table:
        raise gl.vm.UserError("the table has no published value for " + geo + " in " + str(year))

    label = ""
    if "label" in data:
        label = str(data["label"])

    ranked = []
    for code in table:
        ranked.append((table[code], code))
    ranked.sort()

    own = table[geo]
    rank = 1
    ties = []
    above_value = 0
    above_geo = ""
    below_value = 0
    below_geo = ""
    for value, code in ranked:
        if value < own:
            rank = rank + 1
        if code != geo and value == own:
            ties.append(code)
        if value > own:
            if above_geo == "" or value < above_value:
                above_value = value
                above_geo = code
        if value < own:
            if below_geo == "" or value > below_value:
                below_value = value
                below_geo = code

    gap_up = 0
    if above_geo != "":
        gap_up = above_value - own
    gap_down = 0
    if below_geo != "":
        gap_down = own - below_value

    lowest_value = ranked[0][0]
    lowest_geo = ranked[0][1]
    highest_value = ranked[len(ranked) - 1][0]
    highest_geo = ranked[len(ranked) - 1][1]
    median_value = ranked[(len(ranked) - 1) // 2][0]

    if len(ties) > 0:
        verdict = "SHARED_RANK"
    else:
        verdict = "ALONE_AT_RANK"

    return {
        "year": year,
        "geo": geo,
        "value_1e2": own,
        "rank": rank,
        "countries": len(ranked),
        "verdict": verdict,
        "tied_codes": ",".join(ties),
        "above_geo": above_geo,
        "above_value_1e2": above_value,
        "gap_up_1e2": gap_up,
        "below_geo": below_geo,
        "below_value_1e2": below_value,
        "gap_down_1e2": gap_down,
        "lowest_geo": lowest_geo,
        "lowest_1e2": lowest_value,
        "highest_geo": highest_geo,
        "highest_1e2": highest_value,
        "median_1e2": median_value,
        "table_label": label,
    }


class PublishedRankWitness(gl.Contract):
    next_id: u256
    records: TreeMap[str, str]
    order: DynArray[str]

    def __init__(self):
        self.next_id = u256(1)

    @gl.public.write
    def record(self, year: u32, geo: str) -> str:
        wanted_year = int(year)
        if not _is_year(wanted_year):
            raise gl.vm.UserError("year is outside the range this contract reads")
        if not _is_country_code(geo):
            raise gl.vm.UserError("geo must be a two letter country code such as DE")

        record_key = str(wanted_year) + "|" + geo
        if self.records.get(record_key, "") != "":
            raise gl.vm.UserError("this country and year are already recorded")

        url = _url(wanted_year)
        source = SOURCE_PREFIX + str(wanted_year) + ":unemployment_rate_pc_act"

        def leader_fn() -> str:
            response = gl.nondet.web.get(url)
            if response.status != 200:
                raise gl.vm.UserError("the data host answered by status " + str(response.status))
            body = response.body.decode("utf-8", "replace")

            summary = _table(body, wanted_year, geo)
            summary["source"] = source

            return json.dumps(summary, sort_keys=True)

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

        result = json.loads(gl.vm.run_nondet(leader_fn, validator_fn))

        record_id = str(int(self.next_id))
        record = {"id": record_id, "record_key": record_key, "rank": result}
        self.records[record_key] = json.dumps(record, sort_keys=True)
        self.order.append(record_key)
        self.next_id = u256(int(self.next_id) + 1)
        return record_id

    @gl.public.view
    def get_record(self, record_id: str) -> str:
        index = record_id.strip()
        if not index.isdigit():
            return "{}"
        position = int(index) - 1
        if position < 0 or position >= len(self.order):
            return "{}"
        return self.records.get(self.order[position], "{}")

    @gl.public.view
    def count(self) -> u32:
        return len(self.order)

    @gl.public.view
    def get_key(self, position: int) -> str:
        if position < 0 or position >= len(self.order):
            return ""
        return self.order[position]
