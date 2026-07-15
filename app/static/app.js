(() => {
  "use strict";
  // Prevent accidental double submissions. Network changes are idempotent, but humans
  // are impressively capable of clicking the same approval button six times.
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => {
      const button = form.querySelector("button[type='submit']");
      if (button) {
        button.disabled = true;
        button.dataset.originalText = button.textContent || "";
        button.textContent = "Working…";
      }
    });
  });
})();
