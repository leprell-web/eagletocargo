const menu = document.querySelector(".mobilemenu");
if (menu) {
  const sections = document.getElementById(menu.getAttribute("aria-controls"));
  menu.addEventListener("click", () => {
    const open = sections.classList.toggle("opened");
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "Close menu" : "Sections";
  });
  menu.closest("nav").addEventListener("keydown", (event) => {
    if (event.key === "Escape" && sections.classList.contains("opened")) {
      menu.click();
      menu.focus();
    }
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
document.documentElement.classList.add("js");
