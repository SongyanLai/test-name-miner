"""Download the Python and Java files of a repository with git."""

import base64
import logging
import os
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

log = logging.getLogger(__name__)

LANGUAGES = {".py": "python", ".java": "java"}
TIMEOUT = 15 * 60  # seconds for one git command

# Git says this when it cannot reach GitHub. The repository is not the problem.
NO_CONNECTION = ("Could not resolve", "Failed to connect")

# To read a file, the parser needs about 100 times as much memory as the file
# size. Files that are larger than this are generated data, not code that people
# write.
MAX_FILE_SIZE = 5_000_000  # bytes


class DownloadError(Exception):
    """Git could not download the repository."""


class Downloader:
    """Runs git, with or without the GitHub token."""

    def __init__(self, token: str = "") -> None:
        # Nobody can type a password here, so git must never ask for one.
        self._without_token = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        self._with_token = dict(self._without_token)
        if token:
            # Give the token to git in environment variables. So it is never
            # visible in the command, in an error message or in a file.
            secret = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            self._with_token.update(
                GIT_CONFIG_COUNT="1",
                GIT_CONFIG_KEY_0="http.https://github.com/.extraHeader",
                GIT_CONFIG_VALUE_0=f"Authorization: Basic {secret}",
            )

    def files(
        self, clone_url: str, use_token: bool = True
    ) -> Iterator[tuple[str, bytes]]:
        """Yield (language, source code) for every Python and Java file.

        A normal clone downloads everything: history, images, all languages.
        We need much less, so we do it in three small steps.
        """
        environment = self._with_token if use_token else self._without_token
        with tempfile.TemporaryDirectory() as folder:
            # 1. Get only the newest commit and the file names, no contents.
            options = ("--quiet", "--depth=1", "--filter=blob:none", "--no-checkout")
            run_git(environment, "clone", *options, "--", clone_url, folder)
            # 2. Tell git which files we want: "*.py" and "*.java".
            #    ("--no-cone" means: these are file patterns, not folders.)
            wanted = ["--no-cone", *(f"*{suffix}" for suffix in LANGUAGES)]
            run_git(environment, "-C", folder, "sparse-checkout", "set", *wanted)
            # 3. Download the contents of these files.
            run_git(environment, "-C", folder, "checkout", "--quiet")

            for path in sorted(Path(folder).rglob("*")):
                language = LANGUAGES.get(path.suffix)
                # Skip links, because they can point to any file on this computer.
                if language is None or path.is_symlink() or not path.is_file():
                    continue
                if path.stat().st_size <= MAX_FILE_SIZE:
                    yield language, path.read_bytes()


def run_git(environment: dict[str, str], *arguments: str) -> None:
    """Run one git command. Raise a DownloadError if it fails.

    Without an internet connection, wait and run the command again. So we do
    not skip a repository only because the connection is gone for some time.
    """
    while True:
        try:
            result = subprocess.run(
                ["git", *arguments],
                env=environment,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise DownloadError("git took too long") from None

        if result.returncode == 0:
            return
        message = result.stderr.strip()
        if not any(text in message for text in NO_CONNECTION):
            raise DownloadError(message)
        log.warning("No connection. Next try in 10 seconds. %s", message)
        time.sleep(10)
