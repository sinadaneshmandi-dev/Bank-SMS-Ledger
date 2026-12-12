"""Bank SMS Ledger for Linux: starts the desktop window, and writes unexpected errors to the log."""

import sys

from bank_ledger.logs import logger, setup_logging
from bank_ledger.ui.main_window import App, report_crash


def main():
    setup_logging()
    sys.excepthook = report_crash
    logger.info("app started")
    App().mainloop()


if __name__ == "__main__":
    main()
