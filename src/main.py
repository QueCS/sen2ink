import logging
import os
from pathlib import Path

from influx import read_measurements, setup_influx, write_measurements
from inky73 import render_dashboard, show_image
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

    stored = read_measurements(config)
    logger.info(f"Last stored measurement:\n{stored.tail(1)}")

    image = render_dashboard(config)
    show_image(image)


if __name__ == "__main__":
    main()
