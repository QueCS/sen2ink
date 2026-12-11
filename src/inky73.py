import io
import logging

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
from inky.auto import auto
from matplotlib.transforms import blended_transform_factory
from PIL import Image

from influx import read_measurements

logger = logging.getLogger(__name__)

matplotlib.use("Agg")
matplotlib.rcParams["font.weight"] = "bold"

black = "#000000"
red = "#ff0000"
green = "#00ff00"

no_decimals = ("voc", "nox", "co2")


def value_str(channel: str, value: float) -> str:
    """Format a channel value for display on the dashboard.

    Args:
        channel: Channel name; ``voc``, ``nox`` and ``co2`` are shown as
            integers, everything else with one decimal.
        value: Numeric value to format.

    Returns:
        The formatted string (e.g. ``"412"`` or ``"21.5"``).
    """
    return f"{value:.0f}" if channel in no_decimals else f"{value:.1f}"


width_px, height_px, dpi = 800, 480, 100

bands = [
    (
        "Climate",
        0.0,
        [("temperature", red, "T°C", 2.5), ("humidity", green, "RH%", 2.5)],
    ),
    ("PM10", 0.0, [("pm10p0", red, "PM10 (µg/m³)", 3.2)]),
    ("CO2", 0.0, [("co2", green, "CO2 (ppm)", 3.0)]),
    ("Indices", 0.0, [("voc", red, "VOC", 2.5), ("nox", green, "NOx", 2.0)]),
]


def build_figure(df: pd.DataFrame, hours: int, timezone: str):
    """Build the multi-band dashboard figure.

    Renders one subplot per band (climate, PM10, CO2, indices) with the
    series defined in ``bands``, annotating the latest value of each channel
    at the right edge. If the DataFrame is empty, a "no data" placeholder is
    rendered instead.

    Args:
        df: Measurements DataFrame as returned by
            :func:`influx.read_measurements`, with a ``time`` column and one
            column per channel.
        hours: Width of the time window to display, in hours.
        timezone: Target timezone for the x-axis (e.g. ``"Europe/Zurich"``).

    Returns:
        The matplotlib :class:`~matplotlib.figure.Figure`.
    """
    logger.info("Building dashboard...")
    figure = plt.figure(
        figsize=(width_px / dpi, height_px / dpi), dpi=dpi, facecolor="white"
    )

    if df is None or df.empty:
        figure.text(
            0.5,
            0.5,
            f"no data in the last {hours} h",
            ha="center",
            va="center",
            fontsize=20,
            color=black,
        )
        return figure

    df = df.copy()
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert(timezone)

    t_end = df["time"].max()
    t_start = t_end - pd.Timedelta(hours=hours)
    df = df[df["time"] >= t_start]

    marker = "o" if len(df) <= 3 else None

    axes = figure.subplots(nrows=len(bands), sharex=True)
    figure.subplots_adjust(left=0.048, right=0.90, top=0.98, bottom=0.07, hspace=0.15)

    for ax, (name, y_min, series) in zip(axes, bands):
        band_max = None
        endpoints = []
        for channel, color, label, linewidth in series:
            if channel not in df.columns:
                continue
            sub = df[["time", channel]].dropna()
            if sub.empty:
                continue
            channel_max = sub[channel].max()
            band_max = channel_max if band_max is None else max(band_max, channel_max)
            ax.plot(
                sub["time"],
                sub[channel],
                color=color,
                label=label,
                linewidth=linewidth,
                marker=marker,
                markersize=4,
            )

            last_value = sub[channel].iloc[-1]
            trans = blended_transform_factory(ax.transAxes, ax.transData)
            endpoints.append(
                (
                    last_value,
                    ax.text(
                        1.01,
                        last_value,
                        value_str(channel, last_value),
                        transform=trans,
                        ha="left",
                        va="center",
                        color=color,
                        fontsize=12,
                        fontweight="bold",
                        clip_on=False,
                    ),
                )
            )

        if band_max is None:
            top = None
        else:
            top = max(band_max * 1.10, y_min + 1.0)

        if top is not None:
            ax.set_ylim(bottom=y_min, top=top)
        else:
            ax.set_ylim(bottom=y_min)

        if top is not None and endpoints:
            min_gap = 0.18 * (top - y_min)
            floor = y_min + 0.05 * (top - y_min)
            endpoints.sort(key=lambda endpoint: endpoint[0])
            target = max(endpoints[0][0], floor)
            endpoints[0][1].set_position((1.01, target))
            for value, text in endpoints[1:]:
                target = max(value, target + min_gap)
                text.set_position((1.01, target))

        if top is not None:
            ax.set_yticks(
                [
                    y_min + (top - y_min) / 3,
                    y_min + 2 * (top - y_min) / 3,
                ]
            )
            ax.set_yticklabels([])

            trans = blended_transform_factory(ax.transAxes, ax.transData)
            ax.text(
                -0.012,
                y_min,
                f"{y_min:g}",
                transform=trans,
                ha="right",
                va="bottom",
                fontsize=12,
                fontweight="bold",
                color=black,
                clip_on=False,
            )
        else:
            ax.set_yticks([])

        ax.grid(True, linewidth=1.5, color="dimgrey")
        ax.set_axisbelow(True)
        ax.legend(
            fontsize=11,
            loc="lower left",
            bbox_to_anchor=(-0.006, -0.08),
            frameon=False,
            ncol=len(series),
            handlelength=1.4,
            columnspacing=1.0,
        )
        ax.tick_params(labelsize=12, colors=black)
        ax.set_facecolor("white")
        for spine in ax.spines.values():
            spine.set_color(black)
            spine.set_linewidth(1.5)

    for ax in axes:
        ax.set_xlim(t_start, t_end)

    tick_fracs = (1.0, 0.75, 0.5, 0.25, 0.0)
    axes[-1].set_xticks([t_end - pd.Timedelta(hours=hours * f) for f in tick_fracs])
    axes[-1].set_xticklabels(
        ["Now" if f == 0.0 else f"-{hours * f:g}h" for f in tick_fracs]
    )

    logger.debug("Done")
    return figure


def render_dashboard(config: dict) -> Image.Image:
    """Render the dashboard image from recent InfluxDB measurements.

    Reads the last ``hours`` of measurements, builds the figure and encodes
    it as PNG.

    Args:
        config: Parsed configuration with ``[dashboard]`` (``hours`` and
            optional ``timezone``) plus the sections needed by
            :func:`influx.read_measurements`.

    Returns:
        The dashboard as a PIL image, sized for the e-ink display.

    Raises:
        KeyError: If the ``[dashboard]`` section is missing.
    """
    logger.info("Rendering dashboard...")
    dashboard_cfg = config.get("dashboard")

    if not dashboard_cfg:
        raise KeyError("Missing [dashboard] section in configuration")

    hours = int(dashboard_cfg["hours"])
    timezone = dashboard_cfg.get("timezone", "UTC")

    df = read_measurements(config, time_range=f"{hours} hours")
    figure = build_figure(df, hours, timezone)

    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=dpi, facecolor="white")
    plt.close(figure)

    buffer.seek(0)
    image = Image.open(buffer)
    image.load()

    logger.debug("Done")
    return image


def show_image(image: Image.Image) -> None:
    """Push an image to the Inky e-ink display.

    Args:
        image: The image to display; closed after being shown.
    """
    logger.info("Displaying dashboard...")
    display = auto()
    logger.debug(f"Display: {display}")

    display.set_image(image)
    display.show()
    image.close()

    logger.debug("Done")
