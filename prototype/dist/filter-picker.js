// The native select owns the committed value. Searching only changes the list of choices.
const pickerPageSize = 60;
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

  setChoices(options) {
    this.options = options;
    this.choices = null;
  }

  searchChoices() {
    const data = this.selectControl.dataset;
    const key = data.filter || data.pairFilter || ("pairSelect" in data || "compareOpponent" in data || "analysisModel" in data || data.graphControl === "focus" ? "model" : "");
    const options = this.options ?? Array.from(this.selectControl.options, option => ({
      value: option.value,
      label: option.textContent.trim(),
      group: option.parentElement.tagName === "OPTGROUP" ? option.parentElement.label : "",
    }));
    return options.map(option => {
      const {value, label = value, group = ""} = typeof option === "string" ? {value: option} : option;
      const valueKey = searchText(value), labelKey = searchText(label);
      const keys = [valueKey, labelKey, ...Array.from(filterAliases(key, value), searchText)];
      return {value, label, group, valueKey, labelKey, keys, searchable: [searchText(group), ...keys].join(" ")};
    });
  }

  open(query = "") {
    this.choices ||= this.searchChoices();
    this.popup = document.createElement("div");
    this.popup.className = "picker-list";
    this.popup.innerHTML = `<div class="picker-options" role="listbox"></div>
      <div class="picker-pages" hidden>
        <button type="button" tabindex="-1" data-picker-page="-1" aria-label="Previous options">‹</button>
        <span role="status"></span>
        <button type="button" tabindex="-1" data-picker-page="1" aria-label="Next options">›</button>
      </div>`;
    this.list = this.popup.firstElementChild;
    this.list.id = this.listId;
    this.list.setAttribute("aria-label", this.input.getAttribute("aria-label"));
    this.pages = this.popup.lastElementChild;
    this.popup.addEventListener("mousedown", event => event.preventDefault());
    this.popup.addEventListener("click", event => {
      const row = event.target.closest("[data-choice]");
      if (row) this.commit(Number(row.dataset.choice));
      const page = event.target.closest("[data-picker-page]");
      if (page) this.highlight(this.start + Number(page.dataset.pickerPage) * pickerPageSize);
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
    // A reported alias can designate several editions. Only an unambiguous
    // alias or a single match should commit automatically on blur.
    const canonical = key ? this.matches.findIndex(choice => choice.valueKey === key || choice.labelKey === key) : -1;
    const exact = key && canonical < 0 ? this.matches.filter(choice => choice.keys.includes(key)) : [];
    this.autoChoice = canonical >= 0 ? canonical : exact.length === 1 ? this.matches.indexOf(exact[0]) : this.matches.length === 1 ? 0 : -1;
    const index = key ? this.autoChoice : this.matches.findIndex(choice => choice.value === this.selectControl.value);
    this.start = -1;
    this.highlight(Math.max(0, index));
  }

  renderChoices(start) {
    this.start = start;
    const end = Math.min(start + pickerPageSize, this.matches.length);
    const fragment = document.createDocumentFragment();
    let previous, parent;
    this.rows = this.matches.slice(start, end).map(({group, label, value}, offset) => {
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
      const index = start + offset;
      const row = document.createElement("div");
      row.id = this.listId + "-" + index;
      row.dataset.choice = index;
      row.setAttribute("role", "option");
      row.setAttribute("aria-posinset", index + 1);
      row.setAttribute("aria-setsize", this.matches.length);
      row.setAttribute("aria-selected", String(value === this.selectControl.value));
      row.textContent = label;
      parent.append(row);
      return row;
    });
    if (!this.rows.length) {
      const message = document.createElement("div");
      message.className = "picker-empty";
      message.setAttribute("role", "status");
      message.textContent = "No matching options";
      fragment.append(message);
    }
    this.list.replaceChildren(fragment);
    this.list.scrollTop = 0;
    this.pages.hidden = this.matches.length <= pickerPageSize;
    if (!this.pages.hidden) {
      this.pages.querySelector('[role="status"]').textContent = `${start + 1}–${end} of ${this.matches.length.toLocaleString("en")}`;
      this.pages.firstElementChild.disabled = start === 0;
      this.pages.lastElementChild.disabled = end === this.matches.length;
    }
  }

  highlight(index) {
    if (this.active >= 0) this.rows?.[this.active - this.start]?.classList.remove("active");
    this.active = Math.min(this.matches.length - 1, Math.max(0, index));
    const start = Math.max(0, this.active - this.active % pickerPageSize);
    if (start !== this.start) this.renderChoices(start);
    const row = this.rows[this.active - start];
    if (!row) { this.input.removeAttribute("aria-activedescendant"); return; }
    row.classList.add("active");
    this.input.setAttribute("aria-activedescendant", row.id);
    // Keep keyboard navigation inside the popup without moving the page itself.
    const rect = row.getBoundingClientRect(), box = this.list.getBoundingClientRect();
    if (rect.bottom > box.bottom) this.list.scrollTop += rect.bottom - box.bottom;
    else if (rect.top < box.top) this.list.scrollTop += rect.top - box.top;
  }

  keydown(event) {
    if (event.isComposing) return;
    if (event.key === "Escape" && this.popup) { event.preventDefault(); this.close(); this.input.select(); return; }
    if (event.key === "Enter") {
      event.preventDefault();
      if (!this.popup) this.open();
      else if (this.active >= 0) this.commit(this.active);
    }
    if (this.popup && (event.key === "PageDown" || event.key === "PageUp")) {
      event.preventDefault();
      this.highlight(this.active + (event.key === "PageDown" ? pickerPageSize : -pickerPageSize));
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    if (!this.popup) { this.open(); return; }
    if (this.matches.length) this.highlight(this.active + (event.key === "ArrowDown" ? 1 : -1));
  }

  commit(index) {
    const choice = this.matches[index];
    const changed = choice.value !== this.selectControl.value;
    if (changed && this.options) this.selectControl.replaceChildren(new Option(choice.label, choice.value, true, true));
    else this.selectControl.value = choice.value;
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
