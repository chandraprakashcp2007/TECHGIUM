const asked = new URLSearchParams(location.search).get("theme");
document.documentElement.dataset.theme = asked ?? localStorage.getItem("hh-theme") ?? "dark";
