# Code guide

This guide explains the code, file by file. Please read the [README](../README.md)
first. It shows how to start the tool and explains the main design decisions.

## From GitHub to the page

This is what happens with one repository:

| Step | File | What happens |
| --- | --- | --- |
| 1 | `miner/github.py` | Get the next repository from the GitHub search |
| 2 | `miner/store.py` | Skip it if it is already finished |
| 3 | `miner/source.py` | Download the `.py` and `.java` files with git |
| 4 | `miner/parser.py` | Find all functions and mark the tests |
| 5 | `miner/words.py` | Cut each function name into words |
| 6 | `miner/analyzer.py` | Count the words of the repository |
| 7 | `miner/store.py` | Send one event to Redis and mark the repository as finished |
| 8 | `visualizer/consumer.py` | Read the event from Redis |
| 9 | `visualizer/ranking.py` | Add the counts to the ranking |
| 10 | `visualizer/app.py` | Tell the browser that there is new data |
| 11 | `visualizer/static/app.js` | Load the new ranking and draw it |

The file `miner/__main__.py` is the loop that repeats steps 1 to 7.

## The miner

### `__main__.py`: the main loop

| Function | What it does |
| --- | --- |
| `main` | Reads the settings, creates the objects and never ends |
| `mine_all` | Goes through the list once and skips finished repositories |
| `mine` | Handles one repository: read, count, send |
| `download_and_count` | Tries three times and then gives up this repository |

- `docker compose stop` sends the signal SIGTERM, and the miner stops at once. This
  is safe, because the current repository was not sent yet.
- One broken repository must not stop the miner. So `download_and_count` catches
  every error. The repository is not marked as finished, so a restart tries it again.
- The second try works without the token, because an organization can refuse it.

### `github.py`: the list of repositories

`repositories()` gives every repository, from most to fewest stars. The GitHub
search has two limits:

1. One search shows at most 1000 results.
2. If a search matches many millions of repositories, GitHub stops early. The answer
   then says `"incomplete_results": true`, and most repositories are missing.

So the code searches one small range after the other:

| Function | What it does |
| --- | --- |
| `repositories` | Goes down through the star ranges: 100000 and more, 49999 to 99999, 24999 to 49998, and so on |
| `_in_range` | Reads one range. If it is too big, it calls itself for the upper half and then for the lower half |
| `_search` | Reads all pages of one search. It returns `None` if the search is too big |
| `_get` | Sends one request. After an error it waits and tries again |
| `seconds_to_wait` | Decides how long to wait |

If all repositories in a range have the same number of stars, `_in_range` cuts the
range of creation dates.

### `source.py`: the download

`Downloader.files()` gives the language and the content of every Python and Java
file. It uses three git commands:

1. `git clone` with `--filter=blob:none --no-checkout` gets only the file names.
2. `git sparse-checkout set` chooses `*.py` and `*.java`.
3. `git checkout` downloads the content of these files.

The files are in a temporary folder that disappears at the end. The code skips links
and files with more than 5 MB. The token goes to git in an environment variable, so
it is never visible in a command or in an error message.

If there is no connection to GitHub, `run_git` waits 10 seconds and runs the same
command again. After every other error it raises a `DownloadError`.

### `parser.py`: the functions

`find_functions()` returns the name of every function and says if it is a test.

- tree-sitter turns the source code into a tree. A query finds the functions in it.
- `is_python_test`: the name starts with `test`.
- `is_java_test`: the method has a test annotation such as `@Test`, or it has the
  JUnit 3 form `public void testSomething()`.

### `words.py`: the words

`split_name()` cuts a name with one regular expression:

| Where it cuts | Example |
| --- | --- |
| At `_` and other special characters | `make_response`: make, response |
| Between a small and a capital letter | `retainAll`: retain, all |
| Before the last capital letter of a group | `parseHTTPResponse`: parse, http, response |

Then it removes empty parts and plain numbers. All words are in lower case.

### `analyzer.py`: the counts

`count_words()` counts the functions and the words of one repository. It has four
groups: Python tests, other Python functions, Java tests, other Java functions.

### `store.py`: Redis

| Key | Type | Content |
| --- | --- | --- |
| `repositories` | stream | One event for each repository |
| `finished` | set | The ids of all finished repositories |

`publish()` changes both keys in one transaction. Redis runs both commands or none
of them. So a repository is never lost and never counted twice.

## The visualizer

### `consumer.py`: read the events

`consume()` runs in its own thread and never ends. It waits until Redis has a new
event. It starts with the oldest event, so a restart gives the same ranking again.

### `ranking.py`: count in memory

| Method | What it does |
| --- | --- |
| `add` | Adds one event and wakes up all waiting threads |
| `wait_for_change` | Sleeps until there is new data or the time is over |
| `snapshot` | Returns the top words for the chosen options |

Many threads use the ranking at the same time, so every method takes a lock first.

### `app.py`: the web server

| Address | Answer |
| --- | --- |
| `/` | The page |
| `/api/ranking` | The ranking as JSON |
| `/api/changes` | A connection that stays open and gives one message for each change |

These are the options of `/api/ranking`:

| Option | Default | Meaning |
| --- | --- | --- |
| `top` | `TOP_WORDS` | Number of words, from 1 to 500 |
| `functions` | `tests` | `tests` or `all` |
| `language` | both | `python` or `java` |
| `hide` | `test` | Words to hide, for example `test,with,and` |

### The page

`index.html` is the structure, `style.css` is the design, and `app.js` is the logic.
After every message from `/api/changes`, `app.js` loads `/api/ranking` and draws the
table again. There is no framework and no build step.

## Docker

Each Dockerfile has three stages:

| Stage | Content |
| --- | --- |
| `base` | Python and the libraries |
| `tests` | `base`, pytest and the tests |
| last stage | `base` and the program. This is the real image |

These lines in `docker-compose.yml` are important:

| Line | Why |
| --- | --- |
| `condition: service_healthy` | The miner and the visualizer start when Redis is ready |
| `restart: unless-stopped` | Docker starts a container again if it crashes |
| `redis-data:/data` | The data stays on disk when a container is deleted |
| `127.0.0.1:...` | Only this computer can open the page |
| `profiles: ["tests"]` | The test containers only run when we ask for them |

## Tests

| File | What it checks |
| --- | --- |
| `test_words.py` | Both examples from the task and other naming styles |
| `test_parser.py` | Which functions are found, and which of them are tests |
| `test_analyzer.py` | The counts for each language |
| `test_github.py` | The order of stars, both search limits, and the waiting times |
| `test_source.py` | Only Python and Java files, waiting without internet, and a secret token |
| `test_store.py` | The event and the mark "finished" are saved together |
| `test_main.py` | Finished repositories are skipped, broken ones do not stop the miner |
| `test_consumer.py` | No event is lost after a network error |
| `test_ranking.py` | Counting, sorting, options, and waking up threads |
| `test_app.py` | The page, its options, and the messages to the browser |

The tests need no network and no token. Small fake objects replace GitHub and Redis.
One test compares our parser with the official Python parser on the Python standard
library.

## Where to change something

| If you want to | Change |
| --- | --- |
| count other functions as tests | `is_python_test` or `is_java_test` in `parser.py` |
| split names in another way | `WORD_BORDER` in `words.py` |
| read other repositories | `_in_range` in `github.py` |
| skip some files | `Downloader.files` in `source.py` |
| send more data | `mine` in `__main__.py`, then `add` in `ranking.py` |
| sort in another way | `snapshot` in `ranking.py` |
| add an option to the page | `index.html`, then `app.py`, then `ranking.py` |

## The task and the code

| The task asks for | Where it is |
| --- | --- |
| Get Python and Java code from GitHub | `github.py`, `source.py` |
| Follow the descending number of stars | `repositories` in `github.py` |
| Be able to process all of GitHub | `_in_range` in `github.py` |
| Work until it is stopped | `main` in `__main__.py` |
| Extract words from function and method names | `parser.py`, `words.py` |
| Handle several naming conventions | `WORD_BORDER` in `words.py` |
| Refresh as soon as there is new data | `consumer.py`, `app.py`, `app.js` |
| Limit the number of top words | "Top words" on the page, `TOP_WORDS`, option `top` |
| Two separate containers, producer and consumer | both Dockerfiles, `docker-compose.yml` |
| Instructions for the start | [README](../README.md) |
