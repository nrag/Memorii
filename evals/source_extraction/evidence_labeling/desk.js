"use strict";
const $ = id => document.getElementById(id);
const title = s => s.replaceAll("-", " ").replace(/\b\w/g, c => c.toUpperCase());
const actor = message => title(message.actor_id.split(":").at(-1));
const date = message => message.observed_at.slice(0,10);
const reviewed = label => label.status === "reviewed";
const storageKey = "memorii.reviews." + key;
const languages = ["en","es"];
const blank = () => ({question:"", outcome:null, answer:"", unsafe:"", notes:"", alternatives:[[]], counterevidence:[]});
let book = structuredClone(starter), label, messages, index, set, saved, storageFailed = false;
let selection = null, newest = true, timer;
const part = () => label.parts[index];
const group = () => part().alternatives[set];

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(text, action, cls, active) {
  const b = el("button", text, cls);
  b.onclick = action;
  if (active !== undefined) b.setAttribute("aria-pressed", active);
  return b;
}

function tell(text) {
  $("notice").textContent = text;
  $("notice").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => $("notice").hidden = true, 8500);
}

function localWarning(reason) {
  storageFailed = true;
  $("save").textContent = "Export to save";
  $("save").className = "warn";
  tell(reason);
}

function save() {
  if (storageFailed) return;
  try {
    if (localStorage.getItem(storageKey) !== saved) {
      localWarning("Another tab changed this desk. Export your edits before reloading.");
      return;
    }
    const serialized = JSON.stringify(book);
    localStorage.setItem(storageKey, serialized);
    saved = serialized;
    $("save").textContent = "Saved in this browser";
  } catch {
    localWarning("Local saving unavailable. Use Export JSON to keep your changes.");
  }
}

function nextDraft() {
  const i = book.labels.indexOf(label);
  const order = [...book.labels.slice(i+1), ...book.labels.slice(0,i)];
  const next = order.find(row => !reviewed(row) && row.history.language === label.history.language)
    || order.find(row => !reviewed(row));
  if (next) openLabel(next);
  else tell(reviewed(label) ? "All questions reviewed. Export a copy to keep." : "This is the final draft.");
}

function drawQueue() {
  const total = book.labels.length, done = book.labels.filter(reviewed).length;
  $("meter").max = total;
  $("meter").value = done;
  $("total").textContent = `${done} of ${total} reviewed`;
  $("status").textContent = title(label.status);
  $("status").className = "tag" + (reviewed(label) ? " good" : "");
  $("review").textContent = reviewed(label) ? "Return to draft" : "Mark reviewed";
  const h = label.history;
  const world = book.labels.filter(row => row.history.world === h.world);
  $("world").value = h.world;
  $("count").textContent = `${world.filter(reviewed).length}/${world.length} reviewed`;
  $("languages").replaceChildren(...languages.map(lang => {
    const peer = world.find(row => row.pair_id === label.pair_id && row.history.language === lang);
    return button(lang.toUpperCase() + (reviewed(peer) ? " ✓" : ""), () => openLabel(peer), "", peer === label);
  }));
  const rows = world.filter(row => row.history.language === h.language);
  $("questions").replaceChildren(...rows.map(row => {
    const b = button(null, () => openLabel(row));
    b.setAttribute("aria-current", row === label);
    b.append(el("span", row.domain + (reviewed(row) ? " ✓" : ""), "eyebrow"),
      el("span", row.question || "Untitled question", "title"), el("small", title(row.history.branch)));
    return b;
  }));
}

function pane(writing) {
  $("work").classList.toggle("writing", writing);
  $("read").setAttribute("aria-pressed", !writing);
  $("write").setAttribute("aria-pressed", writing);
}

function openLabel(row) {
  label = row;
  messages = historyOf(label);
  $("queue").classList.remove("open");
  $("find").value = "";
  const h = label.history;
  $("topic").textContent = title(h.world) + " / " + title(label.domain);
  $("question").textContent = label.question || "Edit this question to get started";
  $("question").lang = $("need").lang = $("answer").lang = $("messages").lang = h.language;
  $("history").textContent = `${title(h.branch)} · through #${messages.length} · ${h.clock.slice(0,10)} at ${h.clock.slice(11,16)} UTC`;
  $("overall").value = label.notes;
  drawQueue();
  selectPart(0);
  $("messages").scrollTop = 0;
  $("questions").querySelector("[aria-current=true]").scrollIntoView({block:"nearest"});
  pane(false);
}

function selectPart(i) {
  index = i;
  set = 0;
  $("need").textContent = part().question;
  for (const field of ["answer","unsafe","notes"]) $(field).value = part()[field];
  $("other").open = Boolean(part().notes || label.notes);
  $("advance").textContent = index === label.parts.length - 1 ? "Next draft →" : "Next part →";
  $("form").scrollTop = 0;
  drawChoices();
  drawEvidence();
}

function drawChoices() {
  $("parts").replaceChildren(...label.parts.map((p,i) => {
    let ready = true;
    try { checkPart(p, messages, true); } catch { ready = false; }
    return button(`${i+1}${ready ? " ✓" : ""}`, () => selectPart(i), "", i === index);
  }));
  $("parts").prepend(el("small", "Part"));
  $("outcomes").replaceChildren(...outcomes.map(value => button(title(value), () => {
    part().outcome = value;
    changed();
    $("answer").focus();
  }, "", part().outcome === value)));
  const missing = ["unknown","disputed"].includes(part().outcome);
  $("answerLabel").textContent = missing ? "What is missing or in conflict?" : "What can the messages establish?";
  $("required").textContent = missing ? "(required)" : "(optional)";
  $("setTitle").textContent = missing ? "Relevant context" : "Sufficient evidence";
  $("explain").textContent = missing ?
    "Cite the closest visible context. Explain the gap and flag opposing messages with Counter." :
    "Keep only what is needed together. Add another set if it also works on its own.";
}

function changed() {
  if (reviewed(label)) {
    label.status = "draft";
    drawQueue();
    tell("Edited. Review this question again before exporting.");
  }
  save();
  drawChoices();
}

function drawEvidence() {
  const alternatives = part().alternatives;
  $("sets").replaceChildren(...alternatives.map((items,i) =>
    button(`Set ${i+1} (${new Set(items.map(q => q.source_id)).size})`, () => {
      set = i;
      drawEvidence();
    }, "small", i === set)));
  $("sets").append(button("+ Alternative", () => {
    set = alternatives.push([]) - 1;
    changed();
    drawEvidence();
  }, "link"));
  if (alternatives.length > 1) $("sets").append(button("Remove set", () => {
    if (group().length && !confirm("Remove this set and its quotes?")) return;
    alternatives.splice(set,1);
    set = Math.max(set-1, 0);
    changed();
    drawEvidence();
  }, "link"));
  $("support").replaceChildren(...clips(group()));
  if (!group().length) $("support").append(el("p", "Choose Cite beside a message to start this set.", "empty"));
  $("counter").replaceChildren();
  if (part().counterevidence.length) {
    $("counter").append(el("strong", "Counterevidence for this part"), ...clips(part().counterevidence));
  }
  $("preview").disabled = !group().length;
  $("write").textContent = `Answer (${group().length} quotes)`;
  $("hint").textContent = `Part ${index+1} · Set ${set+1}. Highlight a passage or cite the whole message. Counter adds a conflict to every set for this part.`;
  drawMessages();
}

function clips(items) {
  return items.map((q,i) => {
    const n = messages.findIndex(m => m.source_id === q.source_id);
    const node = el("div", null, "clip");
    const jump = button(`#${n+1} · ${actor(messages[n])}`, () => locate(n));
    jump.append(el("span", q.quote));
    const remove = button("×", () => {
      items.splice(i,1);
      changed();
      drawEvidence();
    });
    remove.setAttribute("aria-label", `Remove quote from message ${n+1}`);
    node.append(jump, remove);
    return node;
  });
}

function locate(n) {
  $("find").value = "";
  pane(false);
  drawMessages();
  const row = $("msg-" + n);
  row.classList.add("spot");
  row.scrollIntoView({block:"center"});
}

function cite(n, counter) {
  const m = messages[n];
  const text = selection?.n === n ? selection.text : m.text;
  const start = encoder.encode(m.text.slice(0, m.text.indexOf(text))).length;
  const quote = {source_id:m.source_id, start, end:start + encoder.encode(text).length, quote:text};
  const target = counter ? part().counterevidence : group();
  try {
    for (const items of counter ? part().alternatives : [group()]) {
      citations([...items, ...part().counterevidence, quote], messages);
    }
  }
  catch (error) { tell(error.message); return; }
  target.push(quote);
  changed();
  drawEvidence();
  if (matchMedia("(max-width:800px)").matches) tell(counter ? "Counterevidence saved." : "Added to set " + (set+1));
}

function transcript(m, n, originalIds) {
  const article = el("article");
  const header = el("div", null, "row wrap");
  header.append(el("strong", actor(m), "name"), el("small", m.source_class),
    el("time", `#${n+1} · ${date(m)}`, "push"));
  article.append(header);
  const origin = m.origin?.occurrence_id;
  if (origin && origin !== m.source_id && originalIds.has(origin)) {
    const source = messages.findIndex(row => row.source_id === origin);
    const from = `Forwarded from ${actor(messages[source])} · #${source+1}`;
    article.append(originalIds.size === messages.length ?
      button(from, () => locate(source), "link") : el("small", from));
  }
  article.append(el("p", m.text, "body"));
  return article;
}

function drawMessages() {
  selection = null;
  const query = $("find").value.trim().toLowerCase();
  const rows = [];
  const ids = new Set(messages.map(m => m.source_id));
  messages.forEach((m,n) => {
    if (!(`#${n+1} ${actor(m)} ${date(m)} ${m.text}`).toLowerCase().includes(query)) return;
    const row = transcript(m, n, ids);
    row.id = "msg-" + n;
    row.dataset.number = n;
    const included = group().some(q => q.source_id === m.source_id);
    const opposed = part().counterevidence.some(q => q.source_id === m.source_id);
    row.classList.toggle("cited", included);
    row.classList.toggle("opposed", opposed);
    const controls = el("div", null, "row");
    controls.append(el("small", [included && "Cited", opposed && "Counter"].filter(Boolean).join(" · ")),
      button("Counter", () => cite(n,true), "small link against push"),
      button("Cite whole", () => cite(n,false), "small cite"));
    // Keep a selection alive while the adjacent button receives a pointer click.
    controls.onmousedown = event => event.preventDefault();
    row.append(controls);
    rows.push(row);
  });
  $("visible").textContent = `${rows.length}/${messages.length}`;
  $("messages").replaceChildren(...(newest ? rows.reverse() : rows));
  if (!rows.length) $("messages").append(el("p","No matches. Clear the filter to see this history.", "empty"));
}

document.addEventListener("selectionchange", () => {
  const range = window.getSelection();
  const p = range.anchorNode?.parentElement;
  const before = selection;
  selection = null;
  if (!range.isCollapsed && p?.matches("#messages article .body") && p.contains(range.focusNode)) {
    selection = {n:Number(p.closest("article").dataset.number), text:range.toString()};
  }
  if (before) $("msg-" + before.n).querySelector(".cite").textContent = "Cite whole";
  if (selection) $("msg-" + selection.n).querySelector(".cite").textContent = "Cite selection";
});

$("preview").onclick = () => {
  const ids = new Set([...group(), ...part().counterevidence].map(q => q.source_id));
  $("previewQuestion").textContent = label.question;
  $("clock").textContent = label.history.clock;
  $("originals").replaceChildren(...messages.flatMap((m,n) =>
    ids.has(m.source_id) ? [transcript(m,n,ids)] : []));
  $("proof").showModal();
};

function editQuestion() {
  const parts = [...label.parts];
  $("changeTitle").textContent = "Edit the question";
  $("changeHelp").textContent = "Only the full question reaches search. Split it into things to check privately. Remember the other language.";
  const fields = $("fields");
  fields.replaceChildren();
  const question = field("Full question", label.question);
  const needs = el("div");
  fields.append(needs);
  function add(p) {
    const item = el("label", "Part to check");
    const text = el("textarea");
    text.value = p.question;
    const remove = button("Remove part", () => {
      if (parts.length === 1) { tell("Keep at least one part."); return; }
      parts.splice(parts.indexOf(p), 1);
      item.remove();
    }, "link");
    item.append(text, remove);
    needs.append(item);
  }
  parts.forEach(add);
  fields.append(button("+ Add part", () => { const p = blank(); parts.push(p); add(p); }, "link"));
  $("apply").onclick = () => {
    const prompts = [...needs.querySelectorAll("textarea")].map(input => input.value.trim());
    if (!question.value.trim() || prompts.some(q => !q)) { alert("Fill in the question and all parts."); return; }
    if (label.parts.some(p => !parts.includes(p)) && !confirm("Discard removed parts and their labels?")) return;
    label.question = question.value.trim();
    label.parts = parts.map((p,i) => ({...p, question:prompts[i]}));
    commitDialog();
  };
  $("change").showModal();
}

function field(name, value) {
  const wrapper = el("label",name);
  const input = el("textarea");
  input.value = value;
  wrapper.append(input);
  $("fields").append(wrapper);
  return input;
}

function newPair() {
  $("changeTitle").textContent = "Add a question pair";
  $("changeHelp").textContent = "Use this branch through the chosen message. Each translation starts with one part. Use Edit to split it later.";
  $("fields").replaceChildren();
  const domain = el("select");
  for (const d of ["knowledge","execution","solver"]) domain.add(new Option(title(d),d));
  const cut = el("select");
  messages.forEach((m,i) => cut.add(new Option(`#${i+1} · ${date(m)} · ${actor(m)} · ${m.text.slice(0,40)}`,i)));
  cut.selectedIndex = messages.length - 1;
  const d = el("label","Question type"), through = el("label","Last visible message");
  d.append(domain);
  through.append(cut);
  $("fields").append(d,through);
  const prompts = [field("English",""), field("Español","")];
  $("apply").onclick = () => {
    if (prompts.some(input => !input.value.trim())) { alert("Write both translations."); return; }
    const pair_id = "custom:" + crypto.randomUUID().replaceAll("-","");
    const h = label.history;
    const rows = languages.map((lang,i) => {
      const history = histories.find(t => t.cuts[0].language === lang && t.cuts[0].world === h.world &&
        t.cuts[0].branch === h.branch).cuts[cut.selectedIndex];
      const question = prompts[i].value.trim();
      return {id:pair_id + ":" + lang, pair_id, history, domain:domain.value, question, status:"draft",
        parts:[{...blank(),question}], notes:""};
    });
    book.labels.push(...rows);
    label = rows.find(row => row.history.language === h.language);
    commitDialog();
  };
  $("change").showModal();
}

function commitDialog() {
  $("change").close();
  label.status = "draft";
  save();
  openLabel(label);
}

for (const field of ["answer","unsafe","notes","overall"]) $(field).oninput = event => {
  if (field === "overall") label.notes = event.target.value;
  else part()[field] = event.target.value;
  changed();
};
$("review").onclick = () => {
  if (reviewed(label)) label.status = "draft";
  else {
    try { checkLabel(label, messages, true); }
    catch (error) { tell(error.message); return; }
    label.status = "reviewed";
    tell("Reviewed. Choose Next draft to continue or Export JSON to keep a copy.");
  }
  drawQueue();
  save();
};
$("advance").onclick = () => index === label.parts.length - 1 ? nextDraft() : selectPart(index+1);
$("next").onclick = nextDraft;
$("edit").onclick = editQuestion;
$("new").onclick = newPair;
$("read").onclick = () => pane(false);
$("write").onclick = () => pane(true);
$("notice").onclick = () => $("notice").hidden = true;
$("world").onchange = event => openLabel(book.labels.find(row =>
  row.history.world === event.target.value && row.history.language === label.history.language));
$("find").oninput = drawMessages;
$("order").onclick = () => {
  newest = !newest;
  $("order").textContent = newest ? "Latest first" : "Oldest first";
  drawMessages();
  $("messages").scrollTop = 0;
};
$("guide").onclick = () => $("help").showModal();
document.querySelectorAll(".close").forEach(b => b.onclick = () => b.closest("dialog").close());
$("openQueue").onclick = () => $("queue").classList.add("open");
$("closeQueue").onclick = () => $("queue").classList.remove("open");
document.addEventListener("keydown", event => {
  if (event.key === "Escape") $("queue").classList.remove("open");
});
$("export").onclick = () => {
  const raw = JSON.stringify(book,null,2);
  try { readBook(raw); } catch (error) { tell(error.message); return; }
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([raw],{type:"application/json"}));
  link.download = "evidence-" + new Date().toISOString().slice(0,19).replaceAll(":","-") + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
};
$("import").onclick = () => $("file").click();
$("file").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  let incoming;
  try {
    incoming = readBook(new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()));
  } catch (error) { tell("Import failed. " + error.message); return; }
  if (!confirm("Replace the entire desk with this export? Export your current edits first if you need to keep them.")) return;
  book = incoming;
  save();
  openLabel(book.labels[0]);
};

try {
  saved = localStorage.getItem(storageKey);
  if (saved !== null) {
    book = readBook(saved);
    $("save").textContent = "Restored from this browser";
  }
} catch {
  localWarning("Local storage unavailable or invalid. Original data left untouched. Import a backup and export edits.");
}
openLabel(book.labels.find(row => !reviewed(row)) || book.labels[0]);
