// Show the ranking, and refresh it as soon as the server has new data.

const options = document.querySelector("#options");
const statusLine = document.querySelector("#status");

// 1. The server sends a message on this connection after every change.
//    If the connection breaks, the browser opens it again by itself.
const changes = new EventSource("/api/changes");
changes.onmessage = refresh;
changes.onopen = () => showStatus("live", "Live");
changes.onerror = () => showStatus("offline", "Connection lost, trying again");

// 2. Also refresh when the user changes an option.
options.addEventListener("change", refresh);
options.addEventListener("submit", (event) => {
  event.preventDefault(); // Enter must not reload the page.
  refresh();
});

let newestRequest = 0;

// Load the ranking for the chosen options and draw it.
async function refresh() {
  newestRequest += 1;
  const thisRequest = newestRequest;
  const parameters = new URLSearchParams(new FormData(options));
  const response = await fetch(`/api/ranking?${parameters}`);
  const ranking = await response.json();
  // A slow old answer must not replace a newer one.
  if (thisRequest === newestRequest) {
    draw(ranking);
  }
}

// Write the numbers and build both tables again.
function draw(ranking) {
  const testsOnly = options.elements.functions.value === "tests";
  setText(document, "#kind", testsOnly ? "test" : "function");
  setText(document, "#repositories", format(ranking.repositories));
  setText(document, "#tests", format(ranking.tests));
  setText(document, "#functions", format(ranking.functions));
  document.querySelector("#empty").hidden = ranking.words.length > 0;

  // The first word has the longest bar. All other bars are relative to it.
  const highest = ranking.words.length > 0 ? ranking.words[0].total : 1;
  const wordRows = ranking.words.map((item, index) => {
    const row = copyTemplate("#word-row");
    setText(row, ".rank", index + 1);
    setText(row, ".word", item.word);
    setText(row, ".total", format(item.total));
    setText(row, ".python-count", format(item.python));
    setText(row, ".java-count", format(item.java));
    drawBar(row.querySelector(".python"), "Python", item.python, highest);
    drawBar(row.querySelector(".java"), "Java", item.java, highest);
    return row;
  });
  document.querySelector("#words").replaceChildren(...wordRows);

  const repositoryRows = ranking.latest.map((item) => {
    const row = copyTemplate("#repository-row");
    setText(row, ".stars", format(item.stars));
    setText(row, ".name", item.name);
    setText(row, ".python-count", format(item.python));
    setText(row, ".java-count", format(item.java));
    return row;
  });
  document.querySelector("#latest").replaceChildren(...repositoryRows);
}

// Set the length of one part of a bar. The title is shown under the mouse.
function drawBar(bar, language, count, highest) {
  bar.style.width = `${(100 * count) / highest}%`;
  bar.title = `${language}: ${format(count)}`;
}

// Show if the connection to the server works.
function showStatus(className, text) {
  statusLine.className = className;
  statusLine.textContent = text;
}

// Make a new empty table row from a template in index.html.
function copyTemplate(selector) {
  const template = document.querySelector(selector);
  return template.content.firstElementChild.cloneNode(true);
}

// textContent never runs HTML code, so strange names from GitHub are harmless.
function setText(parent, selector, text) {
  parent.querySelector(selector).textContent = text;
}

function format(number) {
  return number.toLocaleString("en-US"); // 12345 -> 12,345
}
