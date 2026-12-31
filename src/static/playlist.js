const selected = document.getElementById("selected");
const available = document.getElementById("available");
const filter = document.getElementById("song-filter");

function filterSongs() {
  const query = filter.value.trim().toLowerCase();
  for (const row of available.children) {
    row.hidden = !row.textContent.toLowerCase().includes(query);
  }
}

filter.hidden = false;
filter.addEventListener("input", filterSongs);
filter.addEventListener("keydown", (event) => {
  if (event.key === "Enter") event.preventDefault();
});

// Checked inputs are submitted in document order, including repeated tracks.
function addMoveButtons(row) {
  for (const up of [true, false]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = up ? "↑" : "↓";
    button.setAttribute("aria-label", "Move " + row.querySelector("label").textContent.trim() + (up ? " up" : " down"));
    button.onclick = () => {
      const other = up ? row.previousElementSibling : row.nextElementSibling;
      if (!other) return;
      if (up) other.before(row);
      else other.after(row);
      button.focus();
    };
    row.append(button);
  }
}

for (const row of selected.children) addMoveButtons(row);

document.getElementById("playlist-editor").addEventListener("change", (event) => {
  const input = event.target;
  if (input.name !== "song_id") return;
  const row = input.closest("li");
  if (input.checked) {
    selected.append(row);
    addMoveButtons(row);
  } else {
    row.querySelectorAll("button").forEach((button) => button.remove());
    available.prepend(row);
    filterSongs();
  }
});
