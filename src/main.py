import logging
import os
from pathlib import Path

from influx import setup_influx, write_measurements
from sen66 import setup_sen66, warm_up_and_measure
from utils import load_config, setup_logger

os.chdir(Path(__file__).resolve().parent)


def main():
    config = load_config("../config.toml")

    logger = setup_logger(config)
    logger = logging.getLogger("main")
    logger.debug(f"Loaded config: {config}")

    sen66_device = setup_sen66(config)
    data = warm_up_and_measure(
        device=sen66_device, warm_up_duration=10, measurement_duration=10
    )
    logger.info(f"Writing measurements: {data}")

    with setup_influx(config) as influx_client:
        write_measurements(influx_client, config, data)


if __name__ == "__main__":
    main()
