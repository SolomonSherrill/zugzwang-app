"""UPDATE-1 C3 (UPDATES.md U6, U7, U9): the rules file, as the frontend reads it.

rules_status answers what is in force (the shipped copy or the last good fetched file): the serial, its expiry, each site's Sync switch
and message, the banner, the minimum version and whether this build is below it. With fetch true it first fetches the file again
(zugzwang/core/rules.py: a 5-second limit, nothing about the user sent), on a thread of its own so the dispatch loop never waits on the
network: the frontend asks at launch, beside the update check. A fetch that fails or a file that fails a check leaves the rules in force
as they were, and the answer's "fetch" says what happened.

Part of the sidecar: sidecar/main.py dispatches to it.
"""
from __future__ import annotations

import logging
import threading

from zugzwang.core import rules as core_rules

from . import common

#: the sidecar's one logger, named as main.py's
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset({"rules_status"})


class RulesMixin:
    def rpc_rules_status(self, req_id, fetch: bool = False, raw: str | None = None) -> None:
        """{"serial", "source": "shipped" | "kept", "key", "issued", "expires", "fetch", "banner", "minVersion", "offer", "withdrawn",
        "version", "beta", "web", "belowMinimum", "sites": {site: {"sync", "message"}}}; *fetch* fetches the file again first; *raw*
        (WEB-1 F: the website's page fetched it) is a fetched file handed in, checked and kept as one."""

        def run() -> None:
            try:
                if raw is not None:
                    core_rules.store().take(raw.encode("utf-8"))
                elif fetch:
                    core_rules.store().fetch()
                common._reply(req_id, core_rules.status())
            except Exception as exc:
                logger.exception("rules status failed")
                common._reply_exception(req_id, exc)

        threading.Thread(target=run, name="rules", daemon=True).start()
