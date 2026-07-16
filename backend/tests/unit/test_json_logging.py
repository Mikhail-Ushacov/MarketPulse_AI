import json
import logging

from apps.common.logging import JsonFormatter


def test_json_formatter_emits_one_parsable_line() -> None:
    record = logging.LogRecord(
        "marketpulse.test", logging.WARNING, __file__, 1, "price %s", ("held",), None
    )
    record.request_id = "req-1"
    line = JsonFormatter().format(record)
    data = json.loads(line)
    assert data["message"] == "price held"
    assert data["level"] == "WARNING"
    assert data["request_id"] == "req-1"
    assert "\n" not in line
