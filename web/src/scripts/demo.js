const demo = document.querySelector("#session");
const form = demo.querySelector("form");
const plan = form.querySelector("fieldset");
const patch = form.querySelector("#patch");
const verdict = form.querySelector("#verdict");
const button = form.querySelector("button");
const action = button.querySelector("span");
const symptom = demo.querySelector("#symptom");
const chairs = demo.querySelector("figure");
const lamps = demo.querySelector("#lamps");
const subject = demo.querySelector("h1 b");
const original = subject.textContent;
const headline = demo.querySelector("h1 span");
const missing = headline.textContent;
const bug = symptom.textContent;
const send = action.textContent;

function openSection(id) {
  const section = document.getElementById(id);
  section.open = true;
  section.querySelector("summary").focus();
  section.scrollIntoView();
}

function followLink() {
  if (["#install", "#fair"].includes(location.hash)) openSection(location.hash.slice(1));
}

followLink();
window.addEventListener("hashchange", followLink);
form.hidden = false;
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const roundUp = form.elements.plan.value === "partial";
  if (!plan.hidden) {
    button.focus();
    plan.hidden = true;
    demo.classList.add("chairs-restored");
    headline.textContent = "5 back.";
    symptom.textContent = "Page 3 now shows the last 5 chairs.";
    form.querySelector("#change").textContent = roundUp ? "+ ceil(count / 10)" : "+ count // 10 + 1";
    form.querySelector("#change-text").textContent = roundUp ? "It now rounds up for a partial page." : "It now always adds one more page.";
    patch.hidden = false;
    action.textContent = "Run the lamp test";
  } else if (!patch.hidden) {
    patch.hidden = true;
    const pages = roundUp ? Math.ceil(40 / 10) : Math.floor(40 / 10) + 1;
    const passed = pages === 4;
    subject.textContent = "40 lamps.";
    headline.textContent = `${pages} pages${passed ? "." : "?"}`;
    chairs.hidden = true;
    lamps.hidden = false;
    lamps.querySelector("#empty").hidden = passed;
    verdict.classList.toggle("passed", passed);
    form.querySelector("#outcome").textContent = passed ? "Simulated lamp test passes" : "Simulated lamp test fails";
    form.querySelector("#edge").textContent = `40 lamps → ${pages} pages. ` + (passed ? "Four full pages. No empty page." : "Page 5 is empty. The fix adds a page even when all 40 fit.");
    verdict.hidden = false;
    action.textContent = passed ? "Try Patchground locally" : "Revise your plan";
  } else if (roundUp) {
    openSection("install");
  } else {
    demo.classList.remove("chairs-restored");
    chairs.hidden = false;
    lamps.hidden = true;
    subject.textContent = original;
    headline.textContent = missing;
    symptom.textContent = bug;
    verdict.hidden = true;
    plan.hidden = false;
    action.textContent = send;
    plan.querySelector(":checked").focus();
  }
});
