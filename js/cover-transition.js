(() => {
  // Cover <-> index transition.
  // Forward: the name and the slanted tagline straighten, rise to the top
  // of the screen, then slide right into the header; the tagline turns into "About".
  // Backward (click on the name): the same path played in reverse.

  const DURATION = 1500;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const body = document.body;
  let running = false;

  const nameEl = () => document.querySelector(".top-content h1");
  const taglineEl = () => document.querySelector(".top-content .right-column.contacts");
  const homeEl = () => document.querySelector(".site-header__home");
  const aboutEl = () => document.querySelector(".site-header__about");

  // Cover positions with the tagline's slant removed while measuring
  function coverRects(els) {
    const prev = els.tag.style.transform;
    els.tag.style.transform = "none";
    const rects = {
      name: els.name.getBoundingClientRect(),
      tag: els.tag.getBoundingClientRect(),
      line: els.tag.querySelector("p").getBoundingClientRect(),
    };
    els.tag.style.transform = prev;
    return rects;
  }

  function fixedClone(el, rect) {
    const c = el.cloneNode(true);
    c.classList.add("transition-clone");
    Object.assign(c.style, {
      position: "fixed",
      left: `${rect.left}px`,
      top: `${rect.top}px`,
      width: `${rect.width}px`,
      margin: "0",
      zIndex: "30",
      pointerEvents: "none",
    });
    document.body.append(c);
    return c;
  }

  function measure() {
    const name = nameEl();
    const tag = taglineEl();
    const home = homeEl();
    const about = aboutEl();
    if (!name || !tag || !home || !about) return null;
    return { name, tag, home, about };
  }

  // Vertical move that lines up the centres of two boxes
  const centreDy = (from, to) => to.top + to.height / 2 - (from.top + from.height / 2);

  function play(els, from, to, forward, done) {
    const nameClone = fixedClone(els.name, from.name);
    const tagClone = fixedClone(els.tag, from.tag);
    tagClone.style.transformOrigin = "left center";
    tagClone.querySelectorAll(".cover-letter").forEach((s) => (s.style.transform = ""));

    // "About" travels from where the tagline's first line sits
    const label = document.createElement("span");
    label.className = "transition-clone transition-about";
    label.textContent = els.about.textContent;
    Object.assign(label.style, {
      position: "fixed",
      left: `${from.line.left}px`,
      top: `${from.line.top + from.line.height / 2}px`,
      zIndex: "30",
      pointerEvents: "none",
    });
    document.body.append(label);

    const slant = getComputedStyle(body).getPropertyValue("--slant").trim() || "-16deg";

    const nUp = centreDy(from.name, to.name);
    const nRight = to.name.left - from.name.left;
    const tUp = centreDy(from.line, to.tag);
    const tRight = to.tag.left - from.line.left;

    const path = (up, right, extra = "") => [
      { transform: `translate(0, 0) ${extra}`, offset: 0 },
      { transform: "translate(0, 0)", offset: 0.3 },
      { transform: `translate(0, ${up}px)`, offset: 0.62 },
      { transform: `translate(${right}px, ${up}px)`, offset: 1 },
    ];
    // label is centred on its line vertically
    const labelPath = path(tUp, tRight).map((f) => ({
      ...f,
      transform: `translateY(-50%) ${f.transform}`,
    }));

    const opts = {
      duration: DURATION,
      easing: "cubic-bezier(0.65, 0, 0.35, 1)",
      fill: "both",
      direction: forward ? "normal" : "reverse",
    };
    const fade = (a, b) => [
      { opacity: a, offset: 0 },
      { opacity: a, offset: 0.62 },
      { opacity: b, offset: 0.8 },
      { opacity: b, offset: 1 },
    ];

    const anims = [
      nameClone.animate(path(nUp, nRight), opts),
      tagClone.animate(path(tUp, tRight, `rotate(${slant})`), opts),
      tagClone.animate(fade(1, 0), opts),
      label.animate(labelPath, opts),
      label.animate(fade(0, 1), opts),
    ];

    Promise.all(anims.map((x) => x.finished)).finally(() => {
      nameClone.remove();
      tagClone.remove();
      label.remove();
      done();
    });
  }

  // Cover -> index
  window.coverToIndex = (go) => {
    const els = measure();
    if (reduced || running || !els) return go();
    running = true;

    const from = coverRects(els);
    body.classList.add("is-arriving");
    go();
    // Header is laid out now that the spread is showing
    const to = { name: els.home.getBoundingClientRect(), tag: els.about.getBoundingClientRect() };

    play(els, from, to, true, () => {
      body.classList.remove("is-arriving");
      running = false;
    });
  };

  // Index -> cover
  window.indexToCover = (go) => {
    const els = measure();
    if (reduced || running || !els) return go();
    running = true;

    const to = { name: els.home.getBoundingClientRect(), tag: els.about.getBoundingClientRect() };
    body.classList.add("is-leaving");
    go();
    const from = coverRects(els);

    play(els, from, to, false, () => {
      body.classList.remove("is-leaving");
      running = false;
    });
  };
})();
