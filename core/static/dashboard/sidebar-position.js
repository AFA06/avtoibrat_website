/* Keep the menu at the same place when a link needs a full page load. */
(function () {
  "use strict";
  const admin = location.pathname.startsWith("/admin/");
  const key = admin ? "avtoibrat.admin-sidebar-scroll" : "avtoibrat.student-sidebar-scroll";

  window.addEventListener("load", () => {
    const scroller = admin
      ? document.querySelector("#jazzy-sidebar .sidebar")
      : document.querySelector(".left-sidebar .simplebar-content-wrapper") || document.querySelector(".left-sidebar .menu-content");
    if (!scroller) return;
    try { scroller.scrollTop = Number(sessionStorage.getItem(key)) || 0; } catch (error) { /* Storage may be blocked. */ }
    const save = () => { try { sessionStorage.setItem(key, String(scroller.scrollTop)); } catch (error) { /* Storage may be blocked. */ } };
    scroller.addEventListener("scroll", save, { passive: true });
    window.addEventListener("pagehide", save);
  });
})();
