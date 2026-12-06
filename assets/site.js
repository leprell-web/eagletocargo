const menu = document.querySelector(".mobilemenu");
if (menu) {
  menu.addEventListener("click", () => {
    const open = document.querySelector(".navlinks").classList.toggle("opened");
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "Close menu" : "Sections";
  });
}
const wire = document.querySelector("#latest-dispatches");
if (wire) {
  const filters = wire.querySelectorAll("[data-filter]");
  const dispatches = wire.querySelectorAll("[data-newsdesk]");
  for (const button of filters) {
    button.addEventListener("click", () => {
      const desk = button.dataset.filter;
      for (const filter of filters) {
        filter.setAttribute("aria-pressed", String(filter === button));
      }
      for (const article of dispatches) {
        article.hidden = desk !== "all" && article.dataset.newsdesk !== desk;
      }
    });
  }
}
