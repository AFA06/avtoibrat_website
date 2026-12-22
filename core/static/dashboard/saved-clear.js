(() => {
  const button = document.getElementById("saved-clear-open");
  const dialog = document.getElementById("saved-clear-dialog");
  if (button && dialog) button.addEventListener("click", () => dialog.showModal());
})();
