(function () {
  "use strict";

  const sidebar = document.getElementById("jazzy-sidebar");
  if (!sidebar) return;

  const desktop = window.matchMedia("(min-width: 992px)");
  const label = document.createElement("span");
  label.className = "admin-sidebar-label";
  label.setAttribute("aria-hidden", "true");
  label.hidden = true;
  document.body.append(label);

  const collapsed = () => desktop.matches && document.body.classList.contains("sidebar-collapse");
  const hide = () => { label.hidden = true; };

  sidebar.querySelectorAll(".nav-sidebar .nav-link").forEach((link) => {
    const text = link.querySelector("p")?.textContent.trim();
    if (!text) return;
    link.setAttribute("aria-label", text);

    const show = () => {
      if (!collapsed()) return;
      const bounds = link.getBoundingClientRect();
      label.textContent = text;
      label.style.left = `${sidebar.getBoundingClientRect().right + 8}px`;
      label.style.top = `${bounds.top + bounds.height / 2}px`;
      label.hidden = false;
    };

    link.addEventListener("mouseenter", show);
    link.addEventListener("mouseleave", hide);
    link.addEventListener("focus", show);
    link.addEventListener("blur", hide);
    link.addEventListener("click", hide);
  });

  sidebar.addEventListener("scroll", hide, true);
  window.addEventListener("resize", hide);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hide();
  });
  new MutationObserver(() => {
    if (!collapsed()) hide();
  }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
})();
