"""python -m app.worker [--once]"""

import argparse
import logging
import time

from app.config import get_settings
from app.db.session import session_factory
from app.providers.llm import build_llm
from app.providers.storage import LocalStorage
from app.services.reports import INTAKE_JOB
from app.worker.intake import make_intake_handler
from app.worker.queue import run_one

log = logging.getLogger("app.worker")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("--once", action="store_true", help="drain due jobs, then exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    try:
        llm = build_llm(settings)
    except ValueError as error:
        parser.error(str(error))
    storage = LocalStorage(settings.storage_dir)
    handlers = {INTAKE_JOB: make_intake_handler(llm, storage, settings)}
    log.info("worker started provider=%s", llm.name)
    try:
        while True:
            try:
                worked = run_one(session_factory(), handlers, settings)
            except Exception as error:  # the database may be restarting
                log.error("worker error=%s", type(error).__name__)
                if args.once:
                    raise
                worked = False
            if not worked:
                if args.once:
                    return
                time.sleep(2)
    except KeyboardInterrupt:
        log.info("worker stopped")


if __name__ == "__main__":
    main()
