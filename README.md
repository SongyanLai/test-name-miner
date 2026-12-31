# Test Name Miner

This tool finds the most popular words in the names of test functions on GitHub.
It reads Python and Java code, starts with the repositories that have the most
stars, and shows the ranking on a web page that updates in real time.

![The ranking page](docs/screenshot.png)

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose. The tool was
tested with Docker 26.1.3 and Compose 2.27.1 on Ubuntu 20.04 (WSL 2).

1. Copy `.env.example` to `.env`. Add a GitHub token (see below) to the new file.

   ```
   cp .env.example .env
   ```

2. Start everything:

   ```
   docker compose up --build
   ```

3. Open <http://localhost:8080>. The first words appear after about half a minute.

The first start downloads the images and takes a few minutes. After that, a start
takes a few seconds.

| What you want to do | Command |
| --- | --- |
| Stop (the data stays) | `docker compose stop` |
| Continue where it stopped | `docker compose start` |
| Watch the miner work | `docker compose logs --follow miner` |
| Delete all data and start again | `docker compose down --volumes` |

### GitHub token

The miner also works without a token. But GitHub then allows fewer requests, and
sometimes it [refuses downloads without a login](https://github.blog/changelog/2026-10-19-some-git-over-https-may-temporarily-require-authentication).
You can create a
[fine-grained token](https://github.com/settings/personal-access-tokens/new).
It needs no permissions, because every token can read public repositories.

### Settings

Change these values in `.env`:

| Name | Default | Meaning |
| --- | --- | --- |
| `GITHUB_TOKEN` | empty | GitHub token for the miner |
| `TOP_WORDS` | `20` | Number of words that the page shows at the start |
| `WEB_PORT` | `8080` | The page opens on `http://localhost:<WEB_PORT>` |

You can change the number of words, the language and the hidden words on the page
at any time. The ranking is also available as JSON, for example
`http://localhost:8080/api/ranking?top=10&language=java`.

## How it works

```mermaid
flowchart LR
    GitHub[(GitHub)] -->|repositories and code| Miner
    Miner -->|one event per repository| Redis[(Redis Stream)]
    Redis --> Visualizer
    Visualizer -->|live updates| Browser
```

The [code guide](docs/code-guide.md) explains the code, file by file.

The miner (producer) and the visualizer (consumer) are two separate containers.
They never talk to each other directly. A Redis Stream between them works as a
queue, so each one can stop and start without the other.

**Miner**, for each repository:

1. Take the next repository from the GitHub search, sorted by stars.
2. Download only the `.py` and `.java` files with git.
3. Find all functions with [tree-sitter](https://tree-sitter.github.io) and mark
   the test functions.
4. Split the names into words and count them.
5. Send one event to Redis and mark the repository as finished.

**Visualizer:**

1. Wait for new events in the stream and add the words to the ranking in memory.
2. Tell every open page that there is new data. The page then loads the new
   ranking.

The event is the only thing that both components must agree on. A shortened example:

```json
{
  "id": 596892,
  "name": "pallets/flask",
  "stars": 70000,
  "counts": {
    "python": {
      "test": {"functions": 408, "words": {"test": 426, "template": 59}},
      "other": {"functions": 1054, "words": {"index": 136, "app": 73}}
    },
    "java": {
      "test": {"functions": 0, "words": {}},
      "other": {"functions": 0, "words": {}}
    }
  }
}
```

## My interpretation of the task

**Which functions count?** The goal of the task is *test* functions, but the miner
section speaks about all functions. So the miner reads all functions and marks the
tests. The page shows only tests at the start, and can switch to all functions.

**What is a test function?**

- Python: the name starts with `test`. This is the rule of pytest and unittest.
- Java: the method has a test annotation (`@Test`, `@ParameterizedTest`,
  `@RepeatedTest`, `@TestFactory` or `@TestTemplate`), or it has the JUnit 3 form
  `public void testSomething()`. Large projects such as Elasticsearch still use
  this form.

**Which repositories?** All public repositories, not only those with Python or Java
as the main language. For example, the main language of TensorFlow is C++, but it
has thousands of Python tests. Repositories without Python and Java files are
finished in about one second.

**What is a word?** Both languages mix naming styles, so the same rules work for
both:

| Name | Words |
| --- | --- |
| `make_response` | make, response |
| `retainAll` | retain, all |
| `parseHTTPResponse` | parse, http, response |
| `testLogin_wrongPassword` | test, login, wrong, password |
| `test_utf8_issue_123` | test, utf8, issue |

The word `test` is hidden at the start, because almost every test name has it.

## Design decisions

- **Small star ranges.** One GitHub search shows only 1000 results. And if a search
  matches many millions of repositories, GitHub stops early and misses even the most
  popular ones. So the miner searches one range of stars after the other, from top
  to bottom. If a range is still too big, the miner cuts it into two halves. If too
  many repositories have the same number of stars, it cuts by creation date.
- **git instead of ZIP files or the API.** A partial clone downloads only the files
  that we need. For TensorFlow this is about 18 MB instead of 153 MB. It also costs
  no API requests.
- **tree-sitter instead of regular expressions.** A real parser does not find
  functions in comments or strings. It reads both languages, and it continues after
  a syntax error.
- **One event per repository.** The event and the mark "finished" are saved in one
  Redis transaction. So the miner can stop at any moment, and no repository is lost
  or counted twice.
- **Wait when the internet connection is gone.** The miner tries the same step again
  until it works. It does not go on to the next repository, so the order of stars stays
  correct.
- **The visualizer saves nothing.** After a restart it reads the stream from the
  beginning and builds the same ranking again.
- **Server-Sent Events.** The data only goes from the server to the page, so this is
  simpler than WebSockets, and the browser connects again by itself.

## Known limits

- Star counts change while the miner works. A repository that gains many stars can
  move above the current position. The miner finds it after the next restart.
- A few very large projects have a strong influence on the ranking, because every use
  of a word counts. The number of repositories that use a word would be a good
  second measure.
- Forks are not included, because the GitHub search leaves them out.
- Some special test styles are not found, for example custom Java annotations such
  as `@ClusterTest`.
- Names with unusual capital letters are cut in the wrong place: `OAuth` becomes
  `o` and `auth`.
- The stream grows with every repository, by about 60 KB for very popular projects.
  For millions of repositories, the visualizer should save its counts and delete old
  events.
- One miner works on one repository at a time. This keeps the order of stars.

## Tests

The tests also run in Docker. Each component has its own command:

```
docker compose run --rm --build miner-tests
```

```
docker compose run --rm --build visualizer-tests
```

## Project structure

```
docker-compose.yml        starts all containers
.env.example              template for your settings
docs/code-guide.md        explains the code, file by file
miner/
  Dockerfile
  miner/
    __main__.py           main loop
    github.py             list of repositories, sorted by stars
    source.py             download of the source files with git
    parser.py             functions in the code, test or not
    words.py              words in a function name
    analyzer.py           word counts for one repository
    store.py              events and finished repositories in Redis
  tests/
visualizer/
  Dockerfile
  visualizer/
    app.py                web server
    consumer.py           reads the events from Redis
    ranking.py            word counts in memory
    templates/, static/   the web page
  tests/
```
