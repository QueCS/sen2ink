import logging
import time
from typing import cast

import pandas as pd
from influxdb_client_3 import InfluxDBClient3, Point, WritePrecision

logger = logging.getLogger(__name__)


def extract_fields(data: dict) -> dict:
    """Clean raw measurement data for storage.

    Strips the ``_mean``/``_median`` suffixes from each key and drops any
    field whose value is ``None`` (logged as a warning).

    Args:
        data: Mapping of raw measurement keys (e.g. ``temperature_mean``) to
            their values.

    Returns:
        Mapping of cleaned base keys (e.g. ``temperature``) to non-None values.
    """
    fields = {}

    for key, value in data.items():
        base = key.removesuffix("_mean").removesuffix("_median")
        if value is None:
            logger.warning(f"No value for {base!r} after cleanup, skipping field")
            continue
        fields[base] = value

    return fields


def load_sensor_tag(config: dict) -> str:
    """Read the sensor tag from the configuration.

    Args:
        config: Parsed configuration containing a ``[sen66]`` section.

    Returns:
        The ``sensor_tag`` value used to tag InfluxDB points.

    Raises:
        KeyError: If the ``[sen66]`` section is missing.
    """
    sen66_cfg = config.get("sen66")

    if not sen66_cfg:
        raise KeyError("Missing [sen66] section in configuration")

    return sen66_cfg["sensor_tag"]


def setup_influx(config: dict) -> InfluxDBClient3:
    """Create an InfluxDB client from the configuration.

    Args:
        config: Parsed configuration containing an ``[influx]`` section with
            ``host``, ``database`` and optionally ``token``.

    Returns:
        A connected :class:`InfluxDBClient3` instance, usable as a context
        manager.

    Raises:
        KeyError: If the ``[influx]`` section is missing.
    """
    influx_cfg = config.get("influx")

    if not influx_cfg:
        raise KeyError("Missing [influx] section in configuration")

    client = InfluxDBClient3(
        host=influx_cfg["host"],
        token=influx_cfg.get("token"),
        database=influx_cfg["database"],
    )
    logger.debug(f"Client: {client}")
    return client


def write_measurements(client: InfluxDBClient3, config: dict, data: dict) -> None:
    """Write one batch of sensor measurements to InfluxDB.

    Fields are cleaned via :func:`extract_fields`, tagged with the configured
    sensor tag, timestamped in nanoseconds, and written as a single point.
    Write failures are logged and swallowed.

    Args:
        client: Connected InfluxDB client.
        config: Parsed configuration with ``[influx]`` and ``[sen66]`` sections.
        data: Raw measurement mapping as returned by the SEN66 cleanup step.

    Raises:
        KeyError: If the ``[influx]`` section is missing.
    """
    logger.info(f"Writing to InfluxDB: {data}...")
    influx_cfg = config.get("influx")

    if not influx_cfg:
        raise KeyError("Missing [influx] section in configuration")

    fields = extract_fields(data)
    if not fields:
        logger.warning("No field values to write to InfluxDB")
        return

    sensor_tag = load_sensor_tag(config)
    point = Point(influx_cfg["measurement"]).tag("sensor", sensor_tag)
    for field, value in fields.items():
        point.field(field, value)
    point.time(time.time_ns(), WritePrecision.NS)

    try:
        client.write(record=point)
    except Exception:
        logger.exception("Writing to InfluxDB failed")
        return
    logger.debug("Done")


def read_measurements(config: dict, time_range: str = "24 hours") -> pd.DataFrame:
    """Query recent measurements for the configured sensor from InfluxDB.

    Args:
        config: Parsed configuration with ``[influx]`` and ``[sen66]`` sections.
        time_range: InfluxQL interval string for the lookback window
            (e.g. ``"24 hours"``).

    Returns:
        Query results as a pandas DataFrame ordered by time.

    Raises:
        KeyError: If the ``[influx]`` section is missing.
    """
    influx_cfg = config.get("influx")

    if not influx_cfg:
        raise KeyError("Missing [influx] section in configuration")

    sensor_tag = load_sensor_tag(config)
    measurement = influx_cfg["measurement"]

    query = (
        f'SELECT * FROM "{measurement}" '
        f"WHERE time >= now() - INTERVAL '{time_range}' "
        f"AND sensor = '{sensor_tag}' "
        "ORDER BY time"
    )

    logger.info(f"Reading from InfluxDB: {query}")
    with setup_influx(config) as client:
        df = cast(pd.DataFrame, client.query(query, mode="pandas"))
    logger.debug("Done")
    return df
