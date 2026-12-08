(() => {
  const body = document.querySelector(".index-body");
  if (!body) return;

  function updateActiveIndexState(slug) {
    body.querySelectorAll(".index-entry").forEach((entry) => {
      entry.classList.toggle("is-active", entry.id === slug);
    });
  }

  function entry(project, practice) {
    const a = document.createElement("a");
    a.href = `#${project.slug}`;
    a.id = project.slug;
    a.className = "index-entry";
    a.dataset.practice = project.practice;
    a.title = practice
      ? `${project.title} — ${project.description} (${practice.label})`
      : `${project.title} — ${project.description}`;

    const title = document.createElement("span");
    title.className = "index-title";
    title.textContent = project.title;

    const kind = document.createElement("span");
    kind.className = "index-practice";
    kind.textContent = practice?.label || "";

    a.append(title, kind);
    return a;
  }

  document.addEventListener("projectvisit", (event) => {
    updateActiveIndexState(event.detail?.project?.slug || null);
  });

  document.addEventListener("indexreset", () => {
    updateActiveIndexState(null);
  });

  document.addEventListener("pagechange", (event) => {
    if (event.detail?.page !== 2) {
      updateActiveIndexState(null);
    }
  });

  getProjectsData()
    .then((data) => {
      const practices = Object.fromEntries((data.practices || []).map((x) => [x.id, x]));
      const list = data.projects
        .filter((project) => project.active !== false)
        .sort((a, b) => (a.order ?? Infinity) - (b.order ?? Infinity))
        .map((project) => entry(project, practices[project.practice]));
      body.replaceChildren(...list);
      updateActiveIndexState(document.body.dataset.project || null);
    })
    .catch((err) => console.error("render-index", err));
})();
