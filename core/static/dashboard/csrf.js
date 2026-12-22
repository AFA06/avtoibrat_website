/* Forms may outlive the CSRF token after another tab signs in or a cached panel page is restored. */
(function () {
  "use strict";
  window.avtoCsrfToken = function (fallback = "") {
    const cookie = document.cookie.split(";").map(value => value.trim()).find(value => value.startsWith("csrftoken="));
    return cookie ? decodeURIComponent(cookie.slice("csrftoken=".length)) : fallback;
  };
  function refresh(form, submitter) {
    const method = submitter?.getAttribute("formmethod") || form.method;
    const action = submitter?.getAttribute("formaction") || form.action;
    if (String(method).toLowerCase() !== "post" || new URL(action, location.href).origin !== location.origin) return;
    const token = window.avtoCsrfToken();
    if (!token) return;
    let input = form.querySelector('input[name="csrfmiddlewaretoken"]');
    if (!input) {
      input = document.createElement("input");
      input.type = "hidden"; input.name = "csrfmiddlewaretoken";
      form.appendChild(input);
    }
    input.value = token;
  }
  document.addEventListener("submit", event => {
    if (event.target instanceof HTMLFormElement) refresh(event.target, event.submitter);
  }, true);
  const refreshAll = () => document.querySelectorAll("form").forEach(form => refresh(form));
  window.addEventListener("pageshow", refreshAll);
  document.addEventListener("pjax:load", refreshAll);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshAll(); });
})();
