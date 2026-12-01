"""Push notifications to your phone via ntfy (https://ntfy.sh, free app for iOS/Android).

Anyone who knows the topic name can read and send to it, so use a long random name
(./mac/bot.sh notify makes one) and keep it to yourself.
"""
from __future__ import annotations

import re
import threading

import requests

NTFY = "https://ntfy.sh"
TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class Notifier:
    def __init__(self, topic: str | None, server: str = NTFY):
        self.topic = topic if topic and TOPIC_RE.match(topic) else None
        self.server = server.rstrip("/")

    @property
    def enabled(self) -> bool:
        return self.topic is not None

    def send(self, title: str, message: str, priority: int = 3, tags: str = "", wait: bool = False) -> bool:
        """Send a push message. Runs in the background unless wait=True; never raises."""
        if not self.enabled:
            return False

        def post() -> bool:
            try:
                # title/priority/tags as query parameters: unlike HTTP headers they may contain any UTF-8
                r = requests.post(
                    f"{self.server}/{self.topic}",
                    data=message.encode("utf-8"),
                    params={"title": title, "priority": str(max(1, min(5, priority))), "tags": tags},
                    timeout=10,
                )
                return r.ok
            except requests.RequestException:
                return False

        if wait:
            return post()
        threading.Thread(target=post, daemon=True).start()
        return True
