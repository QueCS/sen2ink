import logging
import os
import time
from pathlib import Path

from influx import setup_influx, write_measurements
from inky73 import render_dashboard, show_image
from sen66 import setup_sen66, warm_up_and_measure
from utils import load_config, setup_logger

os.chdir(Path(__file__).resolve().parent)


def main():
    """Run the Sen2Ink acquisition loop.

    Loads the configuration, initializes the SEN66 sensor and the InfluxDB
    client, then repeatedly: measures a batch of air-quality data, writes it
    to InfluxDB, renders the dashboard and displays it on the e-ink screen,
    sleeping to keep each sequence within ``sequence_duration`` seconds.
    Runs until interrupted.

    Raises:
        KeyError: If the ``[measurement]`` section is missing.
    """
    config = load_config("../config.toml")

    logger = setup_logger(config)
    logger = logging.getLogger("main")
    logger.debug(f"Loaded config: {config}")

    logger.info("Sen2Ink up")

    measurement_cfg = config.get("measurement")

    if not measurement_cfg:
        raise KeyError("Missing [measurement] section in configuration")

    sequence_duration = float(measurement_cfg["sequence_duration"])
    warm_up_duration = int(measurement_cfg["warm_up_duration"])
    measurement_duration = int(measurement_cfg["measurement_duration"])

    sen66_device = setup_sen66(config)

    try:
        with setup_influx(config) as influx_client:
            while True:
                sequence_start = time.monotonic()

                data = warm_up_and_measure(
                    device=sen66_device,
                    warm_up_duration=warm_up_duration,
                    measurement_duration=measurement_duration,
                )
                write_measurements(influx_client, config, data)

                image = render_dashboard(config)
                show_image(image)

                sleep_duration = sequence_duration - (time.monotonic() - sequence_start)
                if sleep_duration > 0:
                    logger.info(f"Sleeping for {sleep_duration:.0f}s")
                    time.sleep(sleep_duration)
                else:
                    logger.warning(
                        "Sequence overran its duration, starting immediately"
                    )
    except KeyboardInterrupt:
        logger.info("Sen2Ink down")


if __name__ == "__main__":
    main()
