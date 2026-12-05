document.documentElement.classList.add("js");
const menu = document.querySelector(".mobilemenu");
if (menu) {
  menu.addEventListener("click", () => {
    const open = document.querySelector(".navlinks").classList.toggle("opened");
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "Close menu" : "Sections";
  });
}
const filters = document.querySelectorAll("[data-filter]");
function filterWire(desk) {
  filters.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.filter === desk)));
  document.querySelectorAll("[data-newsdesk]").forEach(row => {
    row.hidden = desk !== "all" && row.dataset.newsdesk !== desk;
  });
}
filters.forEach(button => button.addEventListener("click", () => filterWire(button.dataset.filter)));
