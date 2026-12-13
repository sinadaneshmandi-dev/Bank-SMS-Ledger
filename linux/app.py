"""Starts the desktop ledger on Windows or Linux and writes unexpected errors to the log."""

import sys

from bank_ledger.logs import logger, setup_logging
from bank_ledger.ui.main_window import App, report_crash


def main():
    setup_logging()
    smoke_test = sys.argv[1:] == ["--smoke-test"]
    if not smoke_test:
        sys.excepthook = report_crash
    logger.info("app started")
    window = App()
    if smoke_test:
        window.update_idletasks()
        window.destroy()
        return
    window.mainloop()


if __name__ == "__main__":
    main()
