// Whole table rows are clickable (the name link stays the keyboard-accessible target).
document.querySelectorAll("tr.mn-click").forEach((row) => {
  row.addEventListener("click", (event) => {
    if (!event.target.closest("a, button")) row.querySelector("a[href]")?.click();
  });
});
