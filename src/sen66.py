import logging
import time
from statistics import mean, median

from sensirion_driver_adapters.i2c_adapter.i2c_channel import I2cChannel
from sensirion_i2c_driver import CrcCalculator, I2cConnection, LinuxI2cTransceiver
from sensirion_i2c_sen66.device import Sen66Device

logger = logging.getLogger(__name__)


def measurements_cleanup(
    measurements: dict, fence_factor: float = 3.0, aggregation: str = "median"
) -> dict:
    """Remove outlier samples and aggregate the remaining ones per channel.

    Samples are filtered with per-channel IQR fences
    (``[Q1 - fence_factor * IQR, Q3 + fence_factor * IQR]``); a sample is
    dropped if any channel falls outside its fence. Surviving samples are
    aggregated per channel and rounded according to the channel's precision
    (one decimal for physical quantities, integers for voc/nox/co2).

    Args:
        measurements: Mapping of ``<channel>_values`` to lists of raw
            samples, all of equal length.
        fence_factor: Multiplier of the IQR used to compute the fences.
        aggregation: Aggregation to apply, either ``"median"`` or ``"mean"``.

    Returns:
        Mapping of ``<channel>_<aggregation>`` to the rounded aggregate, or
        to ``None`` for every channel if all samples were removed.

    Raises:
        ValueError: If ``aggregation`` is not ``"median"`` or ``"mean"``.
    """
    aggregations = {"median": median, "mean": mean}
    try:
        aggregate = aggregations[aggregation]
    except KeyError:
        raise ValueError(
            f"Unknown aggregation {aggregation!r}, expected one of {sorted(aggregations)}"
        ) from None

    rounding = {
        "temperature": 1,
        "humidity": 1,
        "pm1p0": 1,
        "pm2p5": 1,
        "pm4p0": 1,
        "pm10p0": 1,
        "voc": 0,
        "nox": 0,
        "co2": 0,
    }

    n = len(next(iter(measurements.values())))
    fences = {}

    for channel, values in measurements.items():
        s = sorted(values)
        mid = n // 2
        lower_half = s[:mid]
        upper_half = s[mid + (n % 2) :]

        q1 = lower_half[len(lower_half) // 2]
        q3 = upper_half[len(upper_half) // 2]

        iqr = q3 - q1
        fences[channel] = (q1 - fence_factor * iqr, q3 + fence_factor * iqr)

    kept_indices = [
        i
        for i in range(n)
        if all(
            fences[channel][0] <= measurements[channel][i] <= fences[channel][1]
            for channel in measurements
        )
    ]
    removed_indices = [i for i in range(n) if i not in set(kept_indices)]

    removed = len(removed_indices)
    logger.info(f"IQR cleanup removed {removed}/{n} samples")

    for i in removed_indices:
        logger.debug(
            "Removed sample %d: %s",
            i,
            {channel: values[i] for channel, values in measurements.items()},
        )

    if not kept_indices:
        logger.warning("IQR cleanup removed every sample, no values returned")
        return {channel.removesuffix("_values"): None for channel in measurements}

    results = {}
    for channel, values in measurements.items():
        base = channel.removesuffix("_values")
        aggregated = aggregate(values[i] for i in kept_indices)
        digits = rounding[base]
        results[f"{base}_{aggregation}"] = (
            round(aggregated, digits) if digits else round(aggregated)
        )

    return results


def setup_sen66(config: dict) -> Sen66Device:
    """Initialize the SEN66 sensor over I2C.

    Builds the Linux I2C transceiver, connection (with CRC) and channel from
    the ``[sen66]`` section, then resets the device.

    Args:
        config: Parsed configuration containing a ``[sen66]`` section with
            ``i2c_transceiver_path``, ``device_address`` and the CRC
            parameters.

    Returns:
        The reset :class:`Sen66Device`, ready for measurements.

    Raises:
        KeyError: If the ``[sen66]`` section is missing.
    """
    sen66_cfg = config.get("sen66")

    if not sen66_cfg:
        raise KeyError("Missing [sen66] section in configuration")

    i2c_transceiver = LinuxI2cTransceiver(sen66_cfg["i2c_transceiver_path"])
    channel = I2cChannel(
        I2cConnection(i2c_transceiver),
        slave_address=sen66_cfg["device_address"],
        crc=CrcCalculator(
            sen66_cfg["crc_width"],
            sen66_cfg["crc_polynomial"],
            sen66_cfg["crc_init"],
            sen66_cfg["crc_final_xor"],
        ),
    )
    device = Sen66Device(channel)
    device.device_reset()
    logger.debug(f"Device: {device}")
    return device


def warm_up_and_measure(
    device: Sen66Device, warm_up_duration: int, measurement_duration: int
) -> dict:
    """Warm up the sensor, then collect and clean one batch of measurements.

    Starts continuous measurement, waits ``warm_up_duration`` seconds, then
    samples once per second for ``measurement_duration`` seconds. Raw integer
    readings are scaled to physical units (PM in µg/m³, humidity in %,
    temperature in °C, VOC/NOx index, CO2 in ppm) and finally cleaned and
    aggregated via :func:`measurements_cleanup`. Measurement is always stopped
    afterwards, even on error; individual failed reads are skipped.

    Args:
        device: Initialized SEN66 device.
        warm_up_duration: Seconds to let the sensor stabilize before sampling.
        measurement_duration: Number of one-second samples to collect.

    Returns:
        Mapping of ``<channel>_<aggregation>`` to the cleaned aggregate values.
    """
    pm1p0_values = []
    pm2p5_values = []
    pm4p0_values = []
    pm10p0_values = []
    humidity_values = []
    temperature_values = []
    voc_values = []
    nox_values = []
    co2_values = []
    logger.info(f"Warming-up ({warm_up_duration}s)...")
    device.start_continuous_measurement()
    time.sleep(warm_up_duration)
    logger.info(
        f"Collecting measurements ({measurement_duration} over {measurement_duration}s)..."
    )
    try:
        for _ in range(measurement_duration):
            iteration_start = time.perf_counter()
            try:
                values = device.read_measured_values_as_integers()
                if values is None:
                    logger.warning("No data ready from SEN66, skipping iteration")
                    continue

                (
                    pm1p0,
                    pm2p5,
                    pm4p0,
                    pm10p0,
                    humidity,
                    temp,
                    voc,
                    nox,
                    co2,
                ) = values

                pm1p0_values.append(pm1p0 / 10)
                pm2p5_values.append(pm2p5 / 10)
                pm4p0_values.append(pm4p0 / 10)
                pm10p0_values.append(pm10p0 / 10)
                humidity_values.append(humidity / 100)
                temperature_values.append(temp / 200)
                voc_values.append(voc / 10)
                nox_values.append(nox / 10)
                co2_values.append(co2)

                elapsed = time.perf_counter() - iteration_start
                sleep_time = max(0, 1 - elapsed)

                for item, value in zip(
                    (
                        "pm1p0",
                        "pm2p5",
                        "pm4p0",
                        "pm10p0",
                        "humidity",
                        "temp",
                        "voc",
                        "nox",
                        "co2",
                    ),
                    (
                        pm1p0_values[-1],
                        pm2p5_values[-1],
                        pm4p0_values[-1],
                        pm10p0_values[-1],
                        humidity_values[-1],
                        temperature_values[-1],
                        voc_values[-1],
                        nox_values[-1],
                        co2_values[-1],
                    ),
                ):
                    logger.debug(f"{item}: {value}")

                time.sleep(sleep_time)

            except Exception:
                logger.exception("Measurement failed")
                continue
    finally:
        device.stop_measurement()
        logger.debug("Done")

    measurements = {
        "temperature_values": temperature_values,
        "humidity_values": humidity_values,
        "pm1p0_values": pm1p0_values,
        "pm2p5_values": pm2p5_values,
        "pm4p0_values": pm4p0_values,
        "pm10p0_values": pm10p0_values,
        "voc_values": voc_values,
        "nox_values": nox_values,
        "co2_values": co2_values,
    }

    return measurements_cleanup(measurements)
