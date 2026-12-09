import logging
import time

import pandas as pd
from influxdb_client_3 import InfluxDBClient3, Point, WritePrecision

logger = logging.getLogger(__name__)


def extract_fields(data: dict) -> dict:
    fields = {}

    for key, value in data.items():
        base = key.removesuffix("_mean").removesuffix("_median")
        if value is None:
            logger.warning(f"No value for {base!r} after cleanup, skipping field")
            continue
        fields[base] = value

    return fields


def load_sensor_tag(config: dict) -> str:
    sen66_cfg = config.get("sen66")

    if not sen66_cfg:
        raise KeyError("Missing [sen66] section in configuration")

    return sen66_cfg["sensor_tag"]


def setup_influx(config: dict) -> InfluxDBClient3:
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

    logger.debug(f"Writing to InfluxDB: {point}")
    try:
        client.write(record=point)
    except Exception:
        logger.exception("Writing to InfluxDB failed")
        return
    logger.info("Data written to InfluxDB successfully")


def read_measurements(config: dict, time_range: str = "24 hours") -> pd.DataFrame:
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

    logger.debug(f"Reading from InfluxDB: {query}")
    with setup_influx(config) as client:
        df = client.query(query, mode="pandas")
    logger.info("Data read from InfluxDB successfully")
    return df
