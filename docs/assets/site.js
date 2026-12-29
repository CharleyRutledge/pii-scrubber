const one = (selector) => document.querySelector(selector);
const index = document.currentScript.dataset.index;

one(".theme").addEventListener("click", () => {
  const root = document.documentElement;
  const light = matchMedia("(prefers-color-scheme: light)").matches;
  const now = root.dataset.theme || (light ? "light" : "dark");
  root.dataset.theme = now === "dark" ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch { return; }
});

one(".menu").addEventListener("click", (event) => {
  const open = one(".side").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", open);
});

const NAMES = { bash: "Terminal", powershell: "PowerShell", python: "Python", text: "Output", json: "JSON" };
document.querySelectorAll("div.highlighter-rouge").forEach((block) => {
  const language = block.className.match(/language-(\w+)/);
  const bar = document.createElement("div");
  bar.className = "bar";
  bar.innerHTML = `<span>${(language && NAMES[language[1]]) || ""}</span><button type="button">Copy</button>`;
  bar.lastChild.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    await navigator.clipboard.writeText(block.querySelector("code").textContent.trim());
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = "Copy"; }, 1500);
  });
  block.prepend(bar);
});

document.querySelectorAll("main table").forEach((table) => {
  const wrap = document.createElement("div");
  wrap.className = "scroll";
  table.replaceWith(wrap);
  wrap.append(table);
});

const heads = [...document.querySelectorAll("main h2[id], main h3[id]")];
if (heads.length > 1) {
  const links = heads.map((head) => {
    const item = document.createElement("li");
    if (head.tagName === "H3") item.className = "deep";
    const link = document.createElement("a");
    link.href = `#${head.id}`;
    link.textContent = head.textContent;
    item.append(link);
    one(".toc ul").append(item);
    return link;
  });
  const mark = () => {
    const passed = heads.filter((head) => head.getBoundingClientRect().top < 140).length;
    const end = innerHeight + scrollY >= document.body.scrollHeight - 4;
    const current = end && scrollY > 0 ? heads.length - 1 : Math.max(0, passed - 1);
    links.forEach((link, at) => link.toggleAttribute("aria-current", at === current));
  };
  addEventListener("scroll", mark, { passive: true });
  mark();
}
one(".toc").hidden = heads.length < 2;

const finder = one(".finder");
const words = finder.querySelector("input");
const results = finder.querySelector("ul");
let pages;

function row(page, query) {
  const item = document.createElement("li");
  const link = document.createElement("a");
  const at = Math.max(0, page.text.toLowerCase().indexOf(query) - 40);
  const detail = document.createElement("small");
  detail.textContent = query ? `${at ? "... " : ""}${page.text.slice(at, at + 130)} ...` : page.section;
  link.href = page.url;
  link.append(page.title, detail);
  item.append(link);
  return item;
}

function search() {
  const query = words.value.trim().toLowerCase();
  const found = pages
    .filter((page) => `${page.title} ${page.text}`.toLowerCase().includes(query))
    .sort((a, b) => b.title.toLowerCase().includes(query) - a.title.toLowerCase().includes(query));
  results.replaceChildren(...found.map((page) => row(page, query)));
  if (!found.length) {
    const none = document.createElement("li");
    none.className = "none";
    none.textContent = "Nothing found. Try another word.";
    results.append(none);
  }
}

async function open() {
  pages = pages || (await (await fetch(index)).json());
  words.value = "";
  finder.showModal();
  search();
}

one(".search-open").addEventListener("click", open);
words.addEventListener("input", search);
words.addEventListener("keydown", (event) => {
  if (event.key === "Enter") results.querySelector("a")?.click();
});
finder.addEventListener("click", (event) => {
  if (event.target === finder) finder.close();
});
addEventListener("keydown", (event) => {
  const typing = event.target.closest?.("input, textarea");
  if ((event.key === "/" && !typing) || (event.key === "k" && (event.metaKey || event.ctrlKey))) {
    event.preventDefault();
    if (!finder.open) open();
  }
});

const peek = one(".peek");
if (peek) {
  peek.hidden = false;
  peek.addEventListener("click", () => {
    const shown = one(".letter").classList.toggle("open");
    peek.setAttribute("aria-pressed", shown);
    peek.textContent = shown ? "Show redacted" : "Show original";
  });
}
