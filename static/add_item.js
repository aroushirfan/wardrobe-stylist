/*
 * "+ your own" tags on the add-item form.
 *
 * Clicking "+ your own" shows a small text box (plus a colour picker for
 * colours). "Add" turns the text into a new, selected radio pill, exactly
 * like the built-in ones, so the form submits it the normal way. The
 * server validates it again and saves it as a custom tag with the item.
 */
(function () {
  "use strict";

  // Same rule as CUSTOM_TAG in app.py: lowercase letters, spaces, hyphens; max 20.
  const VALID = /^[a-z][a-z -]{0,19}$/;
  const normalize = (text) => text.toLowerCase().trim().split(/\s+/).join(" ");
  const swatchInput = document.querySelector('input[name="colour_swatch"]');

  document.querySelectorAll("fieldset[data-tag]").forEach((fieldset) => {
    const openBtn = fieldset.querySelector("[data-custom-open]");
    const box = fieldset.querySelector("[data-custom-box]");
    if (!openBtn || !box) return;

    const name = fieldset.dataset.tag; // "colour" or "style"
    const text = box.querySelector('input[type="text"]');
    const picker = box.querySelector('input[type="color"]');
    const error = box.querySelector("[data-custom-error]");

    openBtn.addEventListener("click", () => {
      box.hidden = !box.hidden;
      if (!box.hidden) text.focus();
    });

    function addTag() {
      const value = normalize(text.value);
      if (!VALID.test(value)) {
        error.textContent = "Letters, spaces or - only (max 20).";
        return;
      }
      error.textContent = "";

      // Already a pill with this value? Just select it.
      const existing = [...fieldset.querySelectorAll(`input[name="${name}"]`)]
        .find((input) => input.value === value);
      if (existing) {
        existing.checked = true;
      } else {
        openBtn.before(makePill(value));
      }
      if (picker) swatchInput.value = picker.value;
      text.value = "";
      box.hidden = true;
    }

    function makePill(value) {
      // Built with DOM methods (not innerHTML), so typed text is never parsed as HTML.
      const label = document.createElement("label");
      label.className = "chip chip-new";
      const input = document.createElement("input");
      Object.assign(input, { type: "radio", name, value, required: true, checked: true });
      const span = document.createElement("span");
      if (picker) {
        const swatch = document.createElement("i");
        swatch.className = "swatch";
        swatch.style.background = picker.value;
        span.append(swatch);
      }
      span.append(value);
      label.append(input, span);
      return label;
    }

    box.querySelector("[data-custom-add]").addEventListener("click", addTag);
    // Enter in the text box adds the tag instead of submitting the whole form.
    text.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        addTag();
      }
    });
  });
})();
