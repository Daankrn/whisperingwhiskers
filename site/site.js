// Mobile menu, dropdowns and image lightbox. The site also works without this script.
(() => {
  const header = document.querySelector(".site-header");
  const menuBtn = document.querySelector(".menu-btn");
  menuBtn?.addEventListener("click", () => {
    const open = header.classList.toggle("nav-open");
    menuBtn.setAttribute("aria-expanded", String(open));
  });

  // Only one dropdown open at a time; close on outside click or Escape.
  const dropdowns = [...document.querySelectorAll(".dd")];
  dropdowns.forEach((d) => d.addEventListener("toggle", () => {
    if (d.open) dropdowns.forEach((o) => o !== d && (o.open = false));
  }));
  document.addEventListener("click", (e) => {
    dropdowns.forEach((d) => !d.contains(e.target) && (d.open = false));
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") dropdowns.forEach((d) => (d.open = false));
  });

  // Lightbox: links with class "zoom" open their image full-size.
  const box = document.querySelector(".lightbox");
  if (!box || typeof box.showModal !== "function") return;
  const big = box.querySelector("img");
  let group = [];
  let index = 0;

  const show = (i) => {
    index = (i + group.length) % group.length;
    big.src = group[index].href;
    big.alt = group[index].querySelector("img")?.alt || "";
  };

  document.addEventListener("click", (e) => {
    const link = e.target.closest("a.zoom");
    if (!link || e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    group = [...document.querySelectorAll(`a.zoom[data-group="${link.dataset.group}"]`)];
    box.classList.toggle("single", group.length < 2);
    show(group.indexOf(link));
    box.showModal();
  });

  box.querySelector(".lb-close").addEventListener("click", () => box.close());
  box.querySelector(".lb-prev").addEventListener("click", () => show(index - 1));
  box.querySelector(".lb-next").addEventListener("click", () => show(index + 1));
  box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
  box.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") show(index - 1);
    if (e.key === "ArrowRight") show(index + 1);
  });
  box.addEventListener("close", () => big.removeAttribute("src"));
})();
