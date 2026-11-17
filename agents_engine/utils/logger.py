"""Centralised logging configuration and ANSI colour formatting for PR City Multi-agents modelling.

Configures custom severity levels such as SUCCESS (level 60) and applies ANSI escape
colour sequences according to the log record's severity.
"""

import logging

SUCCESS = 60

logging.addLevelName(SUCCESS, "SUCCESS")

class ColouredFormatter(logging.Formatter):
    """Log record formatter with console colour support using ANSI escape codes.

    Attributes:
        COLOURS (dict): Mapping of logging severity levels to ANSI colour escape sequences.
        RESET (str): ANSI sequence to reset terminal colour formatting.
    """

    COLOURS = {
        logging.INFO: "\x1b[36m",
        logging.WARNING: "\x1b[33m",
        logging.ERROR: "\x1b[31m",
        SUCCESS: "\x1b[32m" 
    }
    RESET = "\x1b[0m"

    def format(self, record: logging.LogRecord) -> str:
        """Applies ANSI colour styling to the log level name and formats the message.

        Args:
            record (logging.LogRecord): Log event record to be formatted and emitted.

        Returns:
            str: Formatted log string wrapped with the corresponding ANSI colour sequences.
        """
        colour = self.COLOURS.get(record.levelno, self.RESET)
        record.levelname = f"{colour}{record.levelname}{self.RESET}"
        record.msg = f"{record.msg}"
        return super().format(record)

handler = logging.StreamHandler()
handler.setFormatter(ColouredFormatter("[%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])

logger = logging.getLogger(__name__)