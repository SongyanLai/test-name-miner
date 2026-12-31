"""The visualizer: a small web server that shows the ranking in real time."""

import logging
import os
import threading
import time
from collections.abc import Iterator

import redis
from flask import Flask, Response, render_template, request

from visualizer.consumer import consume
from visualizer.ranking import LANGUAGES, Ranking

DEFAULT_TOP = int(os.environ.get("TOP_WORDS", "20"))  # words at the start
MAX_TOP = 500  # more words would only make the page slow


def start() -> Flask:
    """Start reading from Redis in the background and return the web server."""
    logging.basicConfig(level=logging.INFO)
    ranking = Ranking()
    client = redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379"), decode_responses=True
    )
    threading.Thread(target=consume, args=(client, ranking), daemon=True).start()
    return create_app(ranking)


def create_app(ranking: Ranking) -> Flask:
    """Build the web server with its three addresses."""
    app = Flask(__name__)

    @app.get("/")
    def page() -> str:
        """The web page. It has no data yet, app.js loads the ranking."""
        return render_template("index.html", top=DEFAULT_TOP, max_top=MAX_TOP)

    @app.get("/api/ranking")
    def get_ranking() -> dict:
        """The ranking as JSON, for example /api/ranking?top=10&language=java

        A wrong option must not break the page. We use the default value then.
        """
        top = request.args.get("top", DEFAULT_TOP, type=int)
        language = request.args.get("language")
        hidden = request.args.get("hide", "test").lower().replace(",", " ").split()
        return ranking.snapshot(
            top=max(1, min(top, MAX_TOP)),
            kind="all" if request.args.get("functions") == "all" else "tests",
            languages=(language,) if language in LANGUAGES else LANGUAGES,
            hidden=set(hidden),
        )

    @app.get("/api/changes")
    def get_changes() -> Response:
        """A connection that stays open. It sends one message for each change."""
        return Response(change_messages(ranking), mimetype="text/event-stream")

    return app


def change_messages(ranking: Ranking) -> Iterator[str]:
    """Yield one message now and one after every change of the ranking.

    The format is called Server-Sent Events: "data: ..." and an empty line.
    """
    version = -1  # older than every real version, so the first message comes now
    while True:
        new_version = ranking.wait_for_change(version, timeout=5)
        if new_version == version:
            # Nothing new. A line that starts with ":" is only a sign of life.
            # If the browser is gone, sending fails and this function ends.
            yield ": nothing new\n\n"
            continue
        version = new_version
        yield f"data: {version}\n\n"
        time.sleep(0.2)  # at most 5 messages per second, so the page is calm
