// The native select owns the committed value. Searching only changes the list of choices.
let pickerSequence = 0;
const searchText = value => String(value).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim();

class ArenaPicker extends HTMLElement {
  connectedCallback() {
    this.selectControl = this.querySelector("select");
    if (!this.selectControl || this.input) return;
    this.listId = "arena-choices-" + ++pickerSequence;
    this.input = document.createElement("input");
    this.input.type = "text";
    this.input.autocomplete = "off";
    this.input.spellcheck = false;
    this.input.setAttribute("role", "combobox");
    this.input.setAttribute("aria-label", this.selectControl.getAttribute("aria-label") || this.parentElement.firstChild.textContent.trim());
    this.input.setAttribute("aria-autocomplete", "list");
    this.input.setAttribute("aria-expanded", "false");
    this.input.placeholder = "Type to search";
    this.selectControl.hidden = true;
    this.prepend(this.input);
    this.sync();
    this.selectControl.addEventListener("change", () => this.sync());
    this.input.addEventListener("focus", () => this.input.select());
    this.input.addEventListener("click", () => {
      if (!this.popup) { this.open(); this.input.select(); }
    });
    this.input.addEventListener("input", () => {
      if (!this.popup) this.open(this.input.value);
      else this.filter(this.input.value);
    });
    this.input.addEventListener("keydown", event => this.keydown(event));
    this.input.addEventListener("blur", () => {
      // Typing an unambiguous choice and tabbing out or clicking Compare also applies it.
      if (this.popup && this.query && this.autoChoice >= 0) this.commit(this.autoChoice);
      else this.close();
    });
  }
  disconnectedCallback() { this.close(); }
  sync() { this.input.value = this.selectControl.selectedOptions[0]?.textContent.trim() || ""; }

  open(query = "") {
    if (!this.choices) {
      const data = this.selectControl.dataset;
      const key = data.filter || data.pairFilter || ("pairSelect" in data || "analysisModel" in data ? "model" : "");
      this.choices = Array.from(this.selectControl.options, option => {
        const group = option.parentElement.tagName === "OPTGROUP" ? option.parentElement.label : "";
        const aliases = filterAliases(key, option.value);
        const label = option.textContent.trim();
        const keys = [option.value, label, ...aliases].map(searchText);
        return {option, group, label, keys, searchable: [group, ...keys].map(searchText).join(" ")};
      });
    }
    this.popup = document.createElement("div");
    this.popup.id = this.listId;
    this.popup.className = "picker-list";
    this.popup.setAttribute("role", "listbox");
    this.popup.setAttribute("aria-label", this.input.getAttribute("aria-label"));
    this.popup.addEventListener("mousedown", event => event.preventDefault());
    this.popup.addEventListener("click", event => {
      const row = event.target.closest("[data-choice]");
      if (row) this.commit(Number(row.dataset.choice));
    });
    document.body.append(this.popup);
    this.input.setAttribute("aria-controls", this.listId);
    this.input.setAttribute("aria-expanded", "true");
    this.onMove = event => {
      if (!this.popup?.contains(event.target)) this.position();
    };
    window.addEventListener("resize", this.onMove);
    window.addEventListener("scroll", this.onMove, true);
    this.position();
    this.filter(query);
  }
  position() {
    const rect = this.input.getBoundingClientRect();
    const below = window.innerHeight - rect.bottom - 8;
    const above = below < 160 && rect.top > below;
    Object.assign(this.popup.style, {
      left: Math.max(4, Math.min(rect.left, window.innerWidth - rect.width - 4)) + "px",
      width: rect.width + "px", maxHeight: Math.max(40, Math.min(320, above ? rect.top - 8 : below)) + "px",
      top: above ? "auto" : rect.bottom + 3 + "px", bottom: above ? window.innerHeight - rect.top + 3 + "px" : "auto",
    });
  }
  filter(query) {
    const key = this.query = searchText(query), words = key.split(/\s+/).filter(Boolean);
    this.matches = key ? this.choices.filter(choice => words.every(word => choice.searchable.includes(word))) : this.choices;
    this.popup.replaceChildren();
    if (!this.matches.length) {
      const message = document.createElement("div");
      message.className = "picker-empty";
      message.setAttribute("role", "status");
      message.textContent = "No matching options";
      this.popup.append(message);
    }
    let previous, parent;
    const fragment = document.createDocumentFragment();
    this.rows = this.matches.map(({group, label, option}, i) => {
      if (group !== previous) {
        previous = group;
        parent = fragment;
        if (group) {
          parent = document.createElement("div");
          parent.setAttribute("role", "group");
          parent.setAttribute("aria-label", group);
          const title = document.createElement("div");
          title.className = "picker-group";
          title.setAttribute("aria-hidden", "true");
          title.textContent = group;
          parent.append(title);
          fragment.append(parent);
        }
      }
      const row = document.createElement("div");
      row.id = this.listId + "-" + i;
      row.dataset.choice = i;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", String(option.selected));
      row.textContent = label;
      parent.append(row);
      return row;
    });
    this.popup.append(fragment);
    // A reported alias can designate several editions. Prefer the actual option value,
    // and only accept typed text on blur when it resolves to one choice.
    const canonical = key ? this.matches.findIndex(choice => searchText(choice.option.value) === key || searchText(choice.label) === key) : -1;
    const exact = key && canonical < 0 ? this.matches.filter(choice => choice.keys.includes(key)) : [];
    this.autoChoice = canonical >= 0 ? canonical : exact.length === 1 ? this.matches.indexOf(exact[0]) : this.matches.length === 1 ? 0 : -1;
    const index = key ? this.autoChoice : this.matches.findIndex(choice => choice.option.selected);
    this.active = -1;
    this.highlight(this.rows.length ? Math.max(0, index) : -1);
  }
  highlight(index) {
    this.rows[this.active]?.classList.remove("active");
    this.active = index;
    const row = this.rows[index];
    if (!row) { this.input.removeAttribute("aria-activedescendant"); return; }
    row.classList.add("active");
    this.input.setAttribute("aria-activedescendant", row.id);
    // Keep keyboard navigation inside the popup without moving the page itself.
    const delta = row.getBoundingClientRect(), box = this.popup.getBoundingClientRect();
    if (delta.bottom > box.bottom) this.popup.scrollTop += delta.bottom - box.bottom;
    else if (delta.top < box.top) this.popup.scrollTop += delta.top - box.top;
  }
  keydown(event) {
    if (event.isComposing) return;
    if (event.key === "Escape" && this.popup) { event.preventDefault(); this.close(); this.input.select(); return; }
    if (event.key === "Enter") {
      event.preventDefault();
      if (!this.popup) this.open();
      else if (this.active >= 0) this.commit(this.active);
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    if (!this.popup) { this.open(); return; }
    if (this.rows.length) this.highlight(Math.max(0, Math.min(this.rows.length - 1, this.active + (event.key === "ArrowDown" ? 1 : -1))));
  }
  commit(index) {
    const choice = this.matches[index];
    const changed = !choice.option.selected;
    this.selectControl.value = choice.option.value;
    this.close();
    this.input.select();
    if (changed) this.selectControl.dispatchEvent(new Event("change", {bubbles: true}));
  }
  close() {
    if (!this.popup) return;
    this.popup.remove();
    this.popup = null;
    this.rows = [];
    this.matches = [];
    window.removeEventListener("resize", this.onMove);
    window.removeEventListener("scroll", this.onMove, true);
    this.input.setAttribute("aria-expanded", "false");
    this.input.removeAttribute("aria-controls");
    this.input.removeAttribute("aria-activedescendant");
    this.sync();
  }
}
customElements.define("arena-picker", ArenaPicker);
