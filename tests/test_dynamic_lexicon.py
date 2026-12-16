"""Strict experimental DynamicDictionary-9 parser tests (synthetic only)."""

from __future__ import annotations

import pytest

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.parsers.dynamic_lexicon import (
    HEADER_SIGNATURE,
    RECORDS_START,
    parse_dynamic_lexicon,
)

from .conftest import INVENTED_WORDS


def test_round_trip_default_fixture() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    result = parse_dynamic_lexicon(data)
    assert result.status == "complete"
    assert result.complete is True
    assert result.signature_ok is True
    assert result.record_count == len(INVENTED_WORDS)
    assert result.consumed_bytes == len(data)
    assert result.trailing_bytes == 0
    assert result.header_u32be == len(INVENTED_WORDS)
    assert result.header_equals_record_count is True
    # Exact recovery in the generator's order (words are not sorted).
    assert [record.word for record in result.records] == list(INVENTED_WORDS)
    # Sequential boundaries: each record starts where the previous ended.
    for previous, current in zip(result.records, result.records[1:], strict=False):
        assert current.offset == previous.next_offset
    # Both prefix classes appear in the default mix.
    assert result.prefix_classes["c0"] > 0
    assert result.prefix_classes["other"] > 0


def test_record_fields_round_trip() -> None:
    data = fixtures.build_record("zavonex", index=0, count=200, timestamp=1_300_000_000)
    lexicon = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: data)
    result = parse_dynamic_lexicon(lexicon)
    assert result.complete is True
    record = result.records[0]
    assert record.prefix == fixtures.default_prefix(0, "zavonex")
    assert len(record.count_bytes) == 2
    assert record.reserved == b"\x00\x00\x00"
    assert record.reserved_flag == 0
    assert record.zero_gap == record.reserved  # deprecated alias
    assert record.timestamp == 1_300_000_000
    assert record.word == "zavonex"


def test_two_byte_count_boundary() -> None:
    # Counts >= 0x80 use the two-byte form; the parser must use the second
    # byte to locate the word instead of mistaking it for the reserved field.
    record = fixtures.build_record("zavonex", count=300)
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    result = parse_dynamic_lexicon(data)
    assert result.complete is True
    assert result.records[0].word == "zavonex"
    assert len(result.records[0].count_bytes) == 2


def test_timestamp_presence_correlates_with_c0_prefix_class() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    result = parse_dynamic_lexicon(data)
    for record in result.records:
        is_c0 = record.prefix[0] == 0xC0
        has_ts_marker = len(record.prefix) == 4 and record.prefix[1] == 0xC0
        if has_ts_marker:
            assert is_c0 and record.timestamp != 0
        else:
            assert record.timestamp == 0


def test_header_value_is_not_trusted_as_count() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS, header_value=9999)
    result = parse_dynamic_lexicon(data)
    assert result.complete is True
    assert result.record_count == len(INVENTED_WORDS)
    assert result.header_u32be == 9999
    assert result.header_equals_record_count is False
    assert "does NOT match" in result.header_interpretation


def test_header_only_is_an_empty_lexicon() -> None:
    result = parse_dynamic_lexicon(fixtures.header_only(0))
    assert result.status == "complete"
    assert result.record_count == 0
    assert result.complete is True


def test_signature_detection_parses_version_without_anchor_bug() -> None:
    from apple_keyboard_migration.formats import detect

    data = fixtures.build_dynamic_lexicon(["zavonex"])
    signature = detect(data)
    assert signature.family == "dynamic-dictionary"
    assert signature.format_id == "DynamicDictionary-9"


def test_signature_mismatch() -> None:
    result = parse_dynamic_lexicon(b"not a dynamic dictionary at all")
    assert result.status == "signature_mismatch"
    assert result.complete is False
    assert result.issues[0].offset == 0


def test_short_header() -> None:
    result = parse_dynamic_lexicon(HEADER_SIGNATURE + b"\x00\x01")
    assert result.status == "short_header"


def test_truncated_record() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    result = parse_dynamic_lexicon(data[:-3])
    assert result.status == "truncated"
    assert result.complete is False
    assert result.issues


def test_prefix_out_of_range_stops_safely() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    mutated = fixtures.with_prefix_out_of_range(data, RECORDS_START)
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "ambiguous"
    assert result.issues[0].offset == RECORDS_START
    assert "0x80..0xC0" in result.issues[0].reason
    assert result.record_count == 0  # no silent skipping


def test_trailing_bytes_are_reported() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    mutated = fixtures.with_trailing_bytes(data, b"EXTRA")
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "ambiguous"
    assert result.trailing_bytes == 5
    assert result.complete is False
    assert result.issues
    assert result.issues[-1].offset == len(data)


def test_invalid_utf8_word_stops_safely() -> None:
    word_offset = fixtures.word_offset_of_first_record(prefix_len=4, count_len=1)
    record = fixtures.build_record("zavonex")
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    mutated = fixtures.with_corrupt_word_utf8(data, word_offset)
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "ambiguous"
    assert any("not valid UTF-8" in issue.reason for issue in result.issues)


def test_unterminated_word_is_truncated() -> None:
    # A single-word lexicon with its terminator removed runs to EOF: the
    # parser must report an unterminated word and stop safely.
    record = fixtures.build_record("zavonex")
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    word_offset = fixtures.word_offset_of_first_record(prefix_len=4, count_len=1)
    terminator = data.find(b"\x00", word_offset)
    assert terminator > 0
    mutated = fixtures.with_removed_terminator(data, terminator)
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "truncated"
    assert any("unterminated" in issue.reason for issue in result.issues)


def test_empty_word_is_ambiguous() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    mutated = fixtures.with_empty_word(data, RECORDS_START)
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "ambiguous"
    assert any("empty word" in issue.reason for issue in result.issues)


def test_nonzero_reserved_prefix_is_ambiguous() -> None:
    record = fixtures.build_record("zavonex")
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    # reserved field starts after prefix(4) + count(1) at offset 24+5
    mutated = fixtures.with_nonzero_gap(data, gap_offset=24 + 4 + 1)
    result = parse_dynamic_lexicon(mutated)
    assert result.status == "ambiguous"
    assert any("reserved field prefix" in issue.reason for issue in result.issues)


def test_reserved_flag_one_is_accepted_and_lossless() -> None:
    from apple_keyboard_migration.parsers.dynamic_lexicon import (
        serialise_dynamic_lexicon,
    )

    record = fixtures.build_record(
        "zavonex",
        prefix=fixtures.PREFIX_C0_TS + b"\x05",
        count=3,
        timestamp=1_303_030_450,
        reserved_flag=1,
    )
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    result = parse_dynamic_lexicon(data)
    assert result.complete is True
    parsed = result.records[0]
    assert parsed.reserved == b"\x00\x00\x01"
    assert parsed.reserved_flag == 1
    assert result.to_summary_dict()["reserved_flags"] == {"0x01": 1}
    assert serialise_dynamic_lexicon(result) == data


def test_unknown_reserved_flag_is_ambiguous() -> None:
    record = fixtures.build_record("zavonex", reserved_flag=2)
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    result = parse_dynamic_lexicon(data)
    assert result.status == "ambiguous"
    assert any("reserved flag 0x02" in issue.reason for issue in result.issues)


def test_unsorted_words_are_reported_not_rejected() -> None:
    # The validated samples are not globally sorted; ordering is observational.
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS, sort_words=False)
    result = parse_dynamic_lexicon(data)
    assert result.complete is True
    assert result.word_order_monotonic is False


def test_sorted_fixture_reports_monotonic() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS, sort_words=True)
    result = parse_dynamic_lexicon(data)
    assert result.complete is True
    assert result.word_order_monotonic is True


def test_fixture_generation_is_deterministic() -> None:
    first = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    second = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    assert first == second


def test_count_stats_and_timestamp_stats_are_structural() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    summary = parse_dynamic_lexicon(data).to_summary_dict()
    assert summary["count_stats"]["min"] >= 1
    assert summary["timestamp_stats"]["present"] > 0
    assert summary["timestamp_stats"]["absent"] > 0


def test_public_summary_contains_no_words_or_metadata() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    summary = parse_dynamic_lexicon(data).to_summary_dict()
    serialised = repr(summary)
    for word in INVENTED_WORDS:
        assert word not in serialised
    assert "prefix_hex" not in serialised
    assert "count_bytes_hex" not in serialised
    assert "reserved_hex" not in serialised
    assert "zero_gap_hex" not in serialised


def test_private_record_preserves_unknown_metadata_verbatim() -> None:
    record = fixtures.build_record("zavonex", index=0, count=300, timestamp=1_300_000_000)
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: record)
    result = parse_dynamic_lexicon(data)
    private = result.records[0].to_private_dict()
    assert bytes.fromhex(private["prefix_hex"]) == fixtures.default_prefix(0, "zavonex")
    assert bytes.fromhex(private["count_bytes_hex"]) == fixtures.encode_count(300)
    assert bytes.fromhex(private["reserved_hex"]) == b"\x00\x00\x00"
    assert private["reserved_prefix_hex"] == "0000"
    assert private["reserved_flag"] == 0
    assert private["reserved_notes"]["prefix_zero_bytes"] == "confirmed"
    assert bytes.fromhex(private["zero_gap_hex"]) == b"\x00\x00\x00"
    assert private["timestamp_raw_u32be"] == 1_300_000_000
    assert private["count_notes"]["encoding"] == "confirmed"
    assert private["count_notes"]["meaning"] == "inferred"
    assert private["timestamp_notes"]["epoch"] == "inferred"


def test_decode_count_variable_length_encoding() -> None:
    from apple_keyboard_migration.parsers.dynamic_lexicon import (
        count_length,
        decode_count,
    )

    assert decode_count(b"\x01") == 1
    assert decode_count(b"\x7e") == 126
    # 2-byte form: high bit of byte0 is the length marker.
    assert count_length(0x7F) == 1
    assert count_length(0x80) == 2
    assert decode_count(b"\x80\x01") == 128  # (0x00) | (0x01<<7)
    assert decode_count(b"\xac\x02") == 300  # 0x2C | (0x02<<7)
    # A value only reachable with the marker model, not LE-u16-padded.
    assert decode_count(b"\x80\xe0") == 0x7000
    assert decode_count(b"\xff\xff") == 0x7FFF


def test_count_rejects_bad_width() -> None:
    from apple_keyboard_migration.parsers.dynamic_lexicon import decode_count

    with pytest.raises(ValueError):
        decode_count(b"")
    with pytest.raises(ValueError):
        decode_count(b"\x80\x01\x00")


def test_dated_flag_gates_timestamp_presence() -> None:
    # A dated record: c0 prefix with prefix[1]==0xC0 and a set timestamp.
    dated = fixtures.build_record(
        "zavonex",
        index=0,
        prefix=fixtures.PREFIX_C0_TS + b"\x05",
        count=3,
        timestamp=1_300_000_000,
    )
    plain = fixtures.build_record(
        "morlavik",
        index=1,
        prefix=fixtures.PREFIX_C0_NOTS + b"\x05",
        count=3,
        timestamp=0,
    )
    data = fixtures.build_dynamic_lexicon(
        ["zavonex", "morlavik"],
        record_factory=lambda w, i: dated if w == "zavonex" else plain,
    )
    result = parse_dynamic_lexicon(data)
    assert result.complete
    rec_by_word = {r.word: r for r in result.records}
    assert rec_by_word["zavonex"].dated_flag is True
    assert rec_by_word["zavonex"].has_timestamp is True
    assert rec_by_word["morlavik"].dated_flag is False
    assert rec_by_word["morlavik"].has_timestamp is False
    summary = result.to_summary_dict()
    assert summary["timestamp_stats"]["dated_flag_records"] == 1
    assert summary["timestamp_stats"]["dated_flag_with_timestamp"] == 1


def test_timestamp_epoch_is_unix_not_cfabsolute() -> None:
    from apple_keyboard_migration.parsers.dynamic_lexicon import (
        CFABSOLUTETIME_EPOCH_OFFSET,
    )

    assert CFABSOLUTETIME_EPOCH_OFFSET == 978307200
    rec = fixtures.build_record(
        "zavonex",
        index=0,
        prefix=fixtures.PREFIX_C0_TS + b"\x00",
        count=3,
        timestamp=1_312_089_280,  # ~2011-07-31 as Unix seconds
    )
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: rec)
    result = parse_dynamic_lexicon(data)
    record = result.records[0]

    # Primary interpretation: raw value IS Unix seconds (not shifted).
    assert record.timestamp_unix() == 1_312_089_280
    # The rejected CFAbsoluteTime reading is still exposed for research, and
    # demonstrably yields the implausible ~2042 value.
    assert record.timestamp_as_cfabsolute() == 1_312_089_280 + 978307200

    private = record.to_private_dict()
    assert private["timestamp_raw_u32be"] == 1_312_089_280
    assert private["timestamp_unix_seconds"] == 1_312_089_280
    assert private["timestamp_notes"]["epoch"] == "inferred"
    assert private["timestamp_notes"]["epoch_applied"].startswith("unix")


def test_summary_reports_unix_year_range_not_2042() -> None:
    rec = fixtures.build_record(
        "zavonex",
        index=0,
        prefix=fixtures.PREFIX_C0_TS + b"\x00",
        count=3,
        timestamp=1_312_089_280,
    )
    data = fixtures.build_dynamic_lexicon(["zavonex"], record_factory=lambda w, i: rec)
    summary = parse_dynamic_lexicon(data).to_summary_dict()
    ts = summary["timestamp_stats"]
    assert ts["epoch"] == "inferred"
    assert ts["epoch_applied"] == "unix"
    assert ts["predicted_year_range"].startswith("2011-")
    assert not ts["predicted_year_range"].startswith("2042-")


def test_serialise_is_byte_for_byte_lossless() -> None:
    from apple_keyboard_migration.parsers.dynamic_lexicon import (
        serialise_dynamic_lexicon,
    )

    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    result = parse_dynamic_lexicon(data)
    assert result.complete
    assert serialise_dynamic_lexicon(result) == data


def test_summary_states_confirmed_vs_inferred() -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    summary = parse_dynamic_lexicon(data).to_summary_dict()
    assert summary["count_stats"]["encoding"] == "confirmed"
    assert summary["count_stats"]["meaning"] == "inferred"
    assert summary["timestamp_stats"]["epoch"] == "inferred"
    assert "flag_codes" in summary
