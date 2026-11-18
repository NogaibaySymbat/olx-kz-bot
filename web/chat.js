const element = id => document.getElementById(id);
const conversation = element("conversation");
const input = element("message");
const form = element("chat-form");
const example = element("show-example");
const reset = element("new-chat");
const priceFormat = new Intl.NumberFormat("kk-KZ");
let search = null;
let busy = false;

const messages = {
  clarify: "Телефонның моделін немесе брендін жазыңыз.",
  rate_limit: "Сұраулар шегіне жеттік. Біраздан кейін қайталап көріңіз немесе OLX-тен ашыңыз.",
  provider_unavailable: "Хабарландырулар қазір жүктелмеді. Қайталап көріңіз немесе OLX-тен ашыңыз.",
  invalid_query: "Сұрағыңызды басқаша жазып көріңіз.",
  model_error: "Жергілікті модельден жауап келмеді. Қолданбаны қайта іске қосып көріңіз.",
  empty: "Осы шарттарға сай бағасы мен фотосы бар хабарландыру табылмады.",
};

function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text) item.textContent = text;
  return item;
}

function toExternal(label, url, className) {
  const link = node("a", className, label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noreferrer";
  return link;
}

async function request(path, payload) {
  const options = payload === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok && !messages[data.status]) throw new Error("Request failed");
  return data;
}

function showThread() {
  element("welcome").hidden = true;
  reset.disabled = busy;
}

function setBusy(value) {
  busy = value;
  element("send").disabled = value;
  reset.disabled = value || !conversation.childElementCount;
}

function listingCard(listing) {
  const link = toExternal("", listing.url, "listing");
  const photo = node("div", "photo");
  const image = node("img");
  image.src = listing.image;
  image.alt = "";
  image.loading = "lazy";
  image.referrerPolicy = "no-referrer";
  image.addEventListener("error", () => image.replaceWith(node("span", "", "Фото қолжетімсіз")));
  photo.append(image);

  const details = node("div", "listing-copy");
  const price = priceFormat.formatToParts(listing.price).map(part =>
    part.type === "group" ? "\u00a0" : part.value
  ).join("");
  details.append(
    node("strong", "listing-price", `${price} ₸`),
    node("span", "listing-title", listing.title),
    node("span", "listing-detail", [
      listing.city,
      {new: "Жаңа", used: "Қолданылған"}[listing.condition],
    ].filter(Boolean).join(" · ")),
  );
  link.append(photo, details);
  return link;
}

function addReply(data, item = node("li", "message assistant")) {
  item.replaceChildren();
  if (data.summary) item.append(node("h2", "", data.summary));
  if (data.status && messages[data.status]) item.append(node("p", "", messages[data.status]));
  if (data.caption) item.append(node("p", "", data.caption));
  if (data.listings?.length) {
    const cards = node("div", "results-grid");
    cards.append(...data.listings.map(listingCard));
    item.append(cards);
  }
  if (data.url) item.append(toExternal("OLX-тен іздеуді ашу", data.url, "result-link"));
  if (!item.isConnected) conversation.append(item);
  item.scrollIntoView({block: "nearest"});
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || busy) return;
  setBusy(true);
  showThread();
  const user = node("li", "message user");
  user.append(node("p", "", text));
  const answer = node("li", "message assistant");
  answer.append(node("p", "", "Іздеп жатырмын…"));
  conversation.append(user, answer);
  answer.scrollIntoView({block: "nearest"});
  input.value = "";
  try {
    const response = await request("/api/chat", {message: text, search});
    if (response.search) search = response.search;
    addReply(response, answer);
  } catch {
    addReply({caption: "Қолданбаға қосылу мүмкін болмады. Қайта жіберіп көріңіз."}, answer);
    if (!input.value) input.value = text;
  } finally {
    setBusy(false);
    if (matchMedia("(pointer: fine)").matches) input.focus({preventScroll: true});
  }
});

input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (input.value.trim() && !busy) form.requestSubmit();
  }
});

document.querySelectorAll("[data-prompt]").forEach(button => {
  button.addEventListener("click", () => {
    input.value = button.dataset.prompt;
    input.focus();
  });
});

example.addEventListener("click", async () => {
  example.disabled = true;
  try {
    const data = await request("/api/example");
    showThread();
    addReply({
      summary: "iPhone 13 · Алматы · 128 ГБ",
      caption: `Сақталған үлгі · ${data.date.split("-").reverse().join(".")}. Бағалар өзгеруі мүмкін.`,
      listings: data.listings,
    });
    reset.disabled = false;
  } catch {
    showThread();
    addReply({caption: "Үлгіні жүктеу мүмкін болмады."});
  } finally {
    example.disabled = false;
  }
});

reset.addEventListener("click", () => {
  if (busy) return;
  search = null;
  conversation.replaceChildren();
  element("welcome").hidden = false;
  input.value = "";
  input.focus();
  reset.disabled = true;
});

