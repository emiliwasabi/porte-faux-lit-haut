const pageNum = document.querySelector(".page-number");
const cover = document.querySelector(".book-layer--cover");
const spread = document.querySelector(".book-layer--spread");
const panels = {
  top: document.querySelector(".top-content"),
  index: document.querySelector(".index-sheet"),
  about: document.querySelector(".about-sheet"),
  gutter: document.querySelector(".book-gutter"),
};
const hosts = {
  topAbove: document.querySelector(".cover-text-host--above"),
  topUnder: document.querySelector(".cover-text-host--under"),
  indexCover: document.querySelector(".index-host--cover"),
  indexAbove: document.querySelector(".index-host--above"),
  indexUnder: document.querySelector(".index-host--under"),
  aboutAbove: document.querySelector(".about-host--above"),
  aboutUnder: document.querySelector(".about-host--under"),
  gutterCover: document.querySelector(".gutter-host--cover"),
  gutterAbove: document.querySelector(".gutter-host--above"),
};

let page = 1;
let previousPage = 1;
let bookOpened = false;
const coverBranch = document.querySelector(".nav-cover-branch");

function mount(el, host) {
  if (!el || !host) return;
  el.hidden = false;
  if (el.parentElement !== host) host.appendChild(el);
}

function layout() {
  if (!panels.top) return;
  mount(panels.top, page === 1 ? hosts.topAbove : hosts.topUnder);
  if (panels.index) {
    if (page === 1) mount(panels.index, hosts.indexCover);
    else if (page === 2) mount(panels.index, hosts.indexAbove);
    else mount(panels.index, hosts.indexUnder);
  }
  if (panels.about) {
    mount(panels.about, page === 3 ? hosts.aboutAbove : hosts.aboutUnder);
  }
  if (panels.gutter) {
    mount(panels.gutter, page === 1 ? hosts.gutterCover : hosts.gutterAbove);
  }
}

function goHome() {
  document.dispatchEvent(new CustomEvent("indexreset"));
  if (page !== 1 && window.indexToCover) window.indexToCover(() => setPage(1));
  else setPage(1);
}

function setPage(n) {
  if (n > 1) bookOpened = true;
  if (n !== page) previousPage = page;
  page = n;
  document.body.dataset.page = String(page);
  if (pageNum) pageNum.textContent = String(page);
  layout();
  coverBranch?.toggleAttribute("hidden", page === 1 || !bookOpened);
  document.dispatchEvent(new CustomEvent("pagechange", { detail: { page } }));
}

document.addEventListener("click", (e) => {
  const t = e.target;
  if (!(t instanceof Element)) return;
  if (t.closest(".jaquette")) {
    if (t.closest(".nav-cover")) {
      e.preventDefault();
      goHome();
    } else if (t.closest(".nav-index")) {
      e.preventDefault();
      document.dispatchEvent(new CustomEvent("indexreset"));
      setPage(2);
    } else if (t.closest(".nav-about")) {
      e.preventDefault();
      document.dispatchEvent(new CustomEvent("indexreset"));
      setPage(3);
    }
    return;
  }
  if (t.closest(".site-header__home")) {
    e.preventDefault();
    goHome();
    return;
  }
  if (t.closest(".site-header__about")) {
    e.preventDefault();
    document.dispatchEvent(new CustomEvent("indexreset"));
    setPage(page === 3 ? 2 : 3);
    return;
  }
  if (t.closest(".gutter-contacts .about-link")) {
    e.preventDefault();
    document.dispatchEvent(new CustomEvent("indexreset"));
    setPage(3);
    return;
  }
  if (page === 3 && !t.closest(".about-lead, .about-colophon")) {
    setPage(previousPage);
    return;
  }
  if (t.closest("a.index-entry") || t.closest(".gutter-contacts a")) return;
  if (page === 1) {
    if (window.coverToIndex) window.coverToIndex(() => setPage(2));
    else setPage(2);
  }
});

setPage(1);
