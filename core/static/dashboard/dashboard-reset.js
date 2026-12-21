(() => {
  const button = document.getElementById("ds-reset-open");
  const dialog = document.getElementById("ds-reset-dialog");
  if (button && dialog) button.addEventListener("click", () => dialog.showModal());
})();
