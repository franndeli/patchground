"use strict";

// Progressive enhancement only. Without JavaScript every command is visible and selectable.

const copyMessages = {
  success: "Copied. Paste into your terminal when you’re ready.",
  failure: "Couldn’t copy. Select the commands and copy them manually.",
};

for (const name of ["hero", "install"]) {
  const button = document.querySelector(`#copy-${name}-command`);
  const content = document.querySelector(`#${name}-command`);
  const status = document.querySelector(`#${name}-copy-status`);
  if (!button || !content || !status || !navigator.clipboard?.writeText) continue;

  button.hidden = false;
  button.addEventListener("click", async () => {
    button.disabled = true;
    status.textContent = "";
    try {
      await navigator.clipboard.writeText(content.textContent.trim());
      status.textContent = copyMessages.success;
    } catch {
      status.textContent = copyMessages.failure;
    } finally {
      button.disabled = false;
    }
  });
}
