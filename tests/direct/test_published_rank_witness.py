import json

CONTRACT = "contracts/published_rank_witness.py"
PATTERN = r".*ecb.*|.*eurostat.*"

LABEL = "Unemployment by sex and age - annual data"

ROWS = {
    "EU27_2020": 5.9,
    "EA21": 6.3,
    "DE": 4.0,
    "PL": 3.0,
    "NL": 3.4,
    "MT": 3.4,
    "IS": 3.4,
    "EL": 10.5,
    "FR": 7.4,
    "CZ": 2.6,
}


def payload(rows=None, label=LABEL, drop=()):
    rows = dict(ROWS) if rows is None else dict(rows)
    index = {}
    values = {}
    position = 0
    for code in rows:
        index[code] = position
        if code not in drop:
            values[str(position)] = rows[code]
        position = position + 1
    return json.dumps(
        {
            "version": "2.0",
            "label": label,
            "id": ["freq", "age", "unit", "sex", "geo", "time"],
            "size": [1, 1, 1, 1, len(rows), 1],
            "value": values,
            "dimension": {"geo": {"category": {"index": index}}},
        }
    )


def install(direct_vm, body=None, status=200):
    direct_vm.clear_mocks()
    text = payload() if body is None else body
    direct_vm.mock_web(PATTERN, {"method": "GET", "status": status, "body": text})


def rank_of(direct_vm, direct_deploy, year=2024, geo="DE"):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    return contract, contract.record(year, geo)


def test_records_the_rank_and_the_neighbours(direct_vm, direct_deploy):
    contract, record_id = rank_of(direct_vm, direct_deploy)
    assert record_id == "1"

    stored = json.loads(contract.get_record("1"))
    assert stored["record_key"] == "2024|DE"
    entry = stored["rank"]
    assert entry["year"] == 2024
    assert entry["geo"] == "DE"
    assert entry["value_1e2"] == 400
    assert entry["rank"] == 6
    assert entry["countries"] == 8
    assert entry["verdict"] == "ALONE_AT_RANK"
    assert entry["tied_codes"] == ""
    assert entry["above_geo"] == "FR"
    assert entry["above_value_1e2"] == 740
    assert entry["gap_up_1e2"] == 340
    assert entry["below_geo"] == "IS"
    assert entry["below_value_1e2"] == 340
    assert entry["gap_down_1e2"] == 60
    assert entry["lowest_geo"] == "CZ"
    assert entry["lowest_1e2"] == 260
    assert entry["highest_geo"] == "EL"
    assert entry["highest_1e2"] == 1050
    assert entry["table_label"] == LABEL
    assert entry["source"] == "eurostat:une_rt_a:2024:unemployment_rate_pc_act"


def test_the_lowest_country_has_no_country_below(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy, geo="CZ")
    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["rank"] == 1
    assert entry["below_geo"] == ""
    assert entry["below_value_1e2"] == 0
    assert entry["gap_down_1e2"] == 0
    assert entry["above_geo"] == "PL"
    assert entry["gap_up_1e2"] == 40
    assert entry["verdict"] == "ALONE_AT_RANK"


def test_the_highest_country_has_no_country_above(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy, geo="EL")
    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["rank"] == 8
    assert entry["above_geo"] == ""
    assert entry["above_value_1e2"] == 0
    assert entry["gap_up_1e2"] == 0
    assert entry["below_geo"] == "FR"
    assert entry["gap_down_1e2"] == 310


def test_equal_values_share_a_rank_and_are_listed(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy, geo="NL")
    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["value_1e2"] == 340
    assert entry["rank"] == 3
    assert entry["tied_codes"] == "IS,MT"
    assert entry["verdict"] == "SHARED_RANK"
    assert entry["above_geo"] == "DE"
    assert entry["gap_up_1e2"] == 60
    assert entry["below_geo"] == "PL"
    assert entry["gap_down_1e2"] == 40


def test_publisher_aggregates_are_not_ranked(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy)
    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["countries"] == 8
    assert "EU27_2020" not in entry["tied_codes"]
    assert entry["lowest_geo"] != "EA21"


def test_a_field_that_is_missing_from_the_table_is_skipped(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, payload(drop=("FR",)))
    contract.record(2024, "DE")

    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["countries"] == 7
    assert entry["rank"] == 6
    assert entry["above_geo"] == "EL"
    assert entry["gap_up_1e2"] == 650


def test_the_median_uses_the_lower_middle_of_an_even_table(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    rows = {"AA": 1.0, "BB": 2.0, "CC": 3.0, "DD": 4.0, "EE": 5.0, "FF": 6.0}
    install(direct_vm, payload(rows=rows))
    contract.record(2024, "CC")

    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["countries"] == 6
    assert entry["median_1e2"] == 300


def test_an_odd_table_takes_the_middle_value(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    rows = {"AA": 1.0, "BB": 2.0, "CC": 3.0, "DD": 4.0, "EE": 9.0}
    install(direct_vm, payload(rows=rows))
    contract.record(2024, "CC")

    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["median_1e2"] == 300


def test_a_country_missing_from_the_table_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, payload(drop=("DE",)))
    with direct_vm.expect_revert("no published value for DE"):
        contract.record(2024, "DE")


def test_a_short_table_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, payload(rows={"AA": 1.0, "BB": 2.0, "CC": 3.0, "DD": 4.0}))
    with direct_vm.expect_revert("too few to rank"):
        contract.record(2024, "CC")


def test_a_reply_that_covers_two_periods_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.loads(payload())
    body["size"] = [1, 1, 1, 1, len(ROWS), 2]
    install(direct_vm, json.dumps(body))
    with direct_vm.expect_revert("more than the requested period"):
        contract.record(2024, "DE")


def test_an_error_status_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, "service unavailable", status=503)
    with direct_vm.expect_revert("answered by status"):
        contract.record(2024, "DE")


def test_a_reply_that_is_not_json_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, "<html>not found</html>")
    with direct_vm.expect_revert("not readable json"):
        contract.record(2024, "DE")


def test_a_reply_without_values_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.loads(payload())
    del body["value"]
    install(direct_vm, json.dumps(body))
    with direct_vm.expect_revert("does not look like a published table"):
        contract.record(2024, "DE")


def test_a_reply_without_the_country_dimension_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.loads(payload())
    body["dimension"] = {}
    install(direct_vm, json.dumps(body))
    with direct_vm.expect_revert("no country dimension"):
        contract.record(2024, "DE")


def test_a_malformed_published_value_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.loads(payload())
    body["value"]["2"] = "4.0.0"
    install(direct_vm, json.dumps(body))
    with direct_vm.expect_revert("more than one decimal point"):
        contract.record(2024, "DE")


def test_a_value_with_too_many_decimals_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.loads(payload())
    body["value"]["2"] = "4.1234567"
    install(direct_vm, json.dumps(body))
    with direct_vm.expect_revert("unusable fraction"):
        contract.record(2024, "DE")


def test_the_year_must_be_in_range(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    with direct_vm.expect_revert("outside the range"):
        contract.record(1989, "DE")
    with direct_vm.expect_revert("outside the range"):
        contract.record(2101, "DE")


def test_an_aggregate_code_is_rejected_as_the_target(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    with direct_vm.expect_revert("two letter country code"):
        contract.record(2024, "EA21")


def test_a_lowercase_code_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    with direct_vm.expect_revert("two letter country code"):
        contract.record(2024, "de")


def test_a_three_letter_code_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    with direct_vm.expect_revert("two letter country code"):
        contract.record(2024, "DEU")


def test_the_same_country_and_year_twice_is_rejected(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy)
    with direct_vm.expect_revert("already recorded"):
        contract.record(2024, "DE")


def test_two_years_of_the_same_country_are_two_records(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm)
    contract.record(2024, "DE")
    contract.record(2019, "DE")

    first = json.loads(contract.get_record("1"))["rank"]
    second = json.loads(contract.get_record("2"))["rank"]
    assert first["year"] == 2024
    assert second["year"] == 2019
    assert second["source"] == "eurostat:une_rt_a:2019:unemployment_rate_pc_act"
    assert contract.count() == 2


def test_the_views_report_the_stored_order(direct_vm, direct_deploy):
    contract, _ = rank_of(direct_vm, direct_deploy)
    assert contract.count() == 1
    assert contract.get_key(0) == "2024|DE"
    assert contract.get_key(1) == ""
    assert contract.get_key(-1) == ""
    assert contract.get_record("2") == "{}"
    assert contract.get_record("first") == "{}"


def test_a_decimal_with_no_fraction_is_read_as_a_whole_number(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    rows = {"AA": "6", "BB": "7", "CC": "8", "DD": "9", "EE": "10"}
    install(direct_vm, payload(rows=rows))
    contract.record(2024, "AA")

    entry = json.loads(contract.get_record("1"))["rank"]
    assert entry["value_1e2"] == 600
    assert entry["rank"] == 1
    assert entry["median_1e2"] == 800
