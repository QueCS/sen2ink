import logging
import tomllib
from logging.handlers import RotatingFileHandler
from pathlib import Path

logger = logging.getLogger(__name__)


def load_config(path: str) -> dict:
    """Load and parse a TOML configuration file.

    Args:
        path: Path to the TOML file.

    Returns:
        The parsed configuration as a dict.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file contains invalid TOML.
    """
    config_path = Path(path)
    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    try:
        with config_path.open("rb") as f:
            config = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"Invalid TOML in {config_path}: {e}") from e

    return config


def setup_logger(config: dict) -> logging.Logger:
    """Configure the root logger from the ``[logging]`` section.

    Clears existing handlers and attaches a rotating file handler (size and
    backup count from config), plus a stdout handler when ``log_to_stdout``
    is enabled.

    Args:
        config: Parsed configuration containing a ``[logging]`` section with
            ``log_lvl``, ``log_dir``, ``log_file``, ``log_max_size``,
            ``log_backup_count`` and optional ``log_to_stdout``.

    Returns:
        The configured root :class:`logging.Logger`.

    Raises:
        KeyError: If the ``[logging]`` section is missing.
        ValueError: If ``log_lvl`` is not a valid logging level name.
    """
    logging_cfg = config.get("logging")
    if not logging_cfg:
        raise KeyError("Missing [logging] section in configuration")

    level = getattr(logging, str(logging_cfg["log_lvl"]).upper(), None)
    if level is None:
        raise ValueError(
            f"Invalid log level {logging_cfg['log_lvl']!r}, expected one of "
            "DEBUG, INFO, WARNING, ERROR, CRITICAL"
        )

    log_dir = Path(logging_cfg["log_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file_path = log_dir / logging_cfg["log_file"]

    logger = logging.getLogger()
    logger.setLevel(level)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    file_handler = RotatingFileHandler(
        log_file_path,
        maxBytes=int(logging_cfg["log_max_size"]) * 1024 * 1024,
        backupCount=int(logging_cfg["log_backup_count"]),
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if logging_cfg.get("log_to_stdout", False):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    return logger
