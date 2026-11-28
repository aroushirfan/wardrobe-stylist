/*
 * Outfit board: click an item -> it goes into its slot.
 *
 * The idea is "state + render":
 *   - Two pieces of state are the single source of truth:
 *       board  = { slotName: item or null }   what's on the board
 *       hidden = Set of optional slot names    slots removed with ×
 *   - Every click only changes that state, then calls render().
 *   - render() redraws slots, "+ add back" chips and card highlights from it.
 * The DOM is never the source of truth, which keeps the logic small and means
 * a different view (version B: an avatar wearing cut-outs) only needs a
 * different render function; the state and click handling stay the same.
 *
 * The state is saved in sessionStorage, so picks survive a new prompt:
 * choose a top under "cosy", then search "smart" for trousers.
 */
(function () {
  "use strict";

  const STORAGE_KEY = "wardrobe-board-v2";
  const boardEl = document.getElementById("board");
  if (!boardEl) return; // not on the style page
  const restoreEl = document.getElementById("slot-restore");

  // One slot per category, read from the server-rendered markup so the
  // category list (and which slots are optional) is only defined in config.py.
  const slotEls = {};
  boardEl.querySelectorAll(".slot").forEach((el) => {
    slotEls[el.dataset.slot] = el;
  });
  const isOptional = (slot) => slotEls[slot].dataset.optional === "true";

  // --- State --------------------------------------------------------------
  // Each picked item is a small plain object built from the card's data-*
  // attributes: { id, category, image, label }.
  let board, hidden;
  loadState();

  function loadState() {
    board = Object.fromEntries(Object.keys(slotEls).map((s) => [s, null]));
    hidden = new Set();
    try {
      const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY)) || {};
      Object.assign(board, saved.items); // unknown/missing slots stay null
      (saved.hidden || []).filter((s) => s in slotEls && isOptional(s)).forEach((s) => hidden.add(s));
    } catch {
      /* corrupted storage: start fresh */
    }
  }

  function saveState() {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ items: board, hidden: [...hidden] }));
  }

  function itemFromCard(card) {
    return {
      id: Number(card.dataset.itemId),
      category: card.dataset.category,
      image: card.dataset.image,
      label: card.querySelector("img").alt, // e.g. "navy top"
    };
  }

  // --- Actions (the only functions that change state) ---------------------
  function pick(item) {
    const current = board[item.category];
    // Clicking the item that's already on the board takes it off again.
    board[item.category] = current && current.id === item.id ? null : item;
    hidden.delete(item.category); // picking a bag brings a hidden bag slot back
    update();
  }

  // ×: a required slot (top/bottom) is just emptied; an optional one is
  // emptied AND taken off the picture.
  function remove(slot) {
    board[slot] = null;
    if (isOptional(slot)) hidden.add(slot);
    update();
  }

  function restore(slot) {
    hidden.delete(slot);
    update();
  }

  // Clear empties the board but keeps hidden slots hidden (a layout choice).
  function clearAll() {
    Object.keys(board).forEach((slot) => (board[slot] = null));
    update();
  }

  function update() {
    saveState();
    render();
  }

  // --- Render: draw everything from the state ------------------------------
  function render() {
    // 1. Slots: hidden, showing the picked image, or showing the empty hint.
    for (const [slot, el] of Object.entries(slotEls)) {
      const item = board[slot];
      const img = el.querySelector("img");
      el.hidden = hidden.has(slot);
      img.hidden = !item;
      el.querySelector(".slot-empty").hidden = !!item;
      // × shows on filled slots, and on empty optional ones (to hide them).
      el.querySelector(".slot-remove").hidden = !item && !isOptional(slot);
      el.classList.toggle("filled", !!item);
      if (item) {
        img.src = item.image;
        img.alt = item.label;
      } else {
        img.removeAttribute("src");
        img.alt = "";
      }
    }

    // 2. "+ Bags" chips for hidden slots, so they can be brought back.
    restoreEl.replaceChildren(...[...hidden].map((slot) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "restore-chip";
      chip.dataset.restore = slot;
      chip.textContent = `+ ${slotEls[slot].dataset.icon} ${slotEls[slot].dataset.label}`;
      return chip;
    }));
    restoreEl.hidden = hidden.size === 0;

    // 3. Cards: mark the ones currently on the board.
    document.querySelectorAll("button.item-card").forEach((card) => {
      const picked = board[card.dataset.category];
      const isPicked = !!picked && picked.id === Number(card.dataset.itemId);
      card.classList.toggle("picked", isPicked);
      card.setAttribute("aria-pressed", String(isPicked));
    });

    // Let other code (the save button below) react to board changes.
    boardEl.dispatchEvent(new CustomEvent("board:change", { detail: board }));
  }

  // --- Events -------------------------------------------------------------
  // One listener on the document instead of one per card ("event delegation").
  document.addEventListener("click", (event) => {
    const card = event.target.closest("button.item-card");
    if (card) return pick(itemFromCard(card));

    const removeBtn = event.target.closest(".slot-remove");
    if (removeBtn) return remove(removeBtn.closest(".slot").dataset.slot);

    const restoreBtn = event.target.closest(".restore-chip");
    if (restoreBtn) return restore(restoreBtn.dataset.restore);

    if (event.target.closest("#clear-board")) return clearAll();
  });
  // Expose read-only access (handy for debugging in the console).
  window.outfitBoard = { getBoard: () => ({ ...board }), clear: clearAll };

  // --- Save outfit ---------------------------------------------------------
  // Kept separate from the board logic: it only *reads* the board and
  // listens for "board:change". The server re-validates everything.
  const saveForm = document.getElementById("save-form");
  const saveBtn = document.getElementById("save-outfit");
  const status = document.getElementById("save-status");

  function pickedIds() {
    return Object.values(board).filter(Boolean).map((item) => item.id);
  }

  function setStatus(message, kind) {
    status.innerHTML = message; // only ever our own fixed strings, never user text
    status.className = "save-status" + (kind ? " " + kind : "");
  }

  // Enable "Save" only when the minimum outfit (top + bottom) is on the board.
  boardEl.addEventListener("board:change", () => {
    const ready = Boolean(board.top && board.bottom);
    saveBtn.disabled = !ready;
    setStatus(ready ? "" : "Pick a top and a bottom to save.");
  });

  saveForm.addEventListener("submit", async (event) => {
    event.preventDefault(); // we send JSON with fetch instead of a page reload
    saveBtn.disabled = true;
    try {
      const response = await fetch(saveForm.dataset.url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: saveForm.elements.name.value, item_ids: pickedIds() }),
      });
      const result = await response.json();
      if (!result.ok) throw new Error(result.error);
      clearAll(); // fires board:change, which resets the status...
      setStatus('Saved! <a href="/outfits">See your outfits</a>', "ok"); // ...so set it after
    } catch (err) {
      saveBtn.disabled = false;
      setStatus("Couldn't save: " + escapeHtml(err.message || "network error"), "error");
    }
  });

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  render();
})();
