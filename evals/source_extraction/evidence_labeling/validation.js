"use strict";
const {histories, starter, key} = JSON.parse(document.getElementById("data").textContent);
const encoder = new TextEncoder();
const seeds = new Map(starter.labels.map(label => [label.id, label]));
const outcomes = ["answerable", "unknown", "disputed"];

function requireValue(test, message) {
  if (!test) throw new Error(message);
}

function exactFields(obj, sample) {
  return obj && typeof obj === "object" && !Array.isArray(obj)
    && Object.keys(sample).length === Object.keys(obj).length
    && Object.keys(sample).every(name => Object.hasOwn(obj, name));
}

function historyOf(label) {
  const h = label.history;
  const timeline = histories.find(t => t.cuts[0].world === h.world &&
    t.cuts[0].language === h.language && t.cuts[0].branch === h.branch);
  const cut = timeline?.cuts.findIndex(c => exactFields(h, c) &&
    Object.keys(c).every(k => h[k] === c[k]));
  requireValue(cut >= 0, "This history is unknown or has changed.");
  return timeline.messages.slice(0, cut + 1);
}

function citations(group, messages) {
  requireValue(Array.isArray(group), "Expected a list of quotes.");
  const ranges = new Map();
  for (const item of group) {
    requireValue(exactFields(item, {source_id:0, start:0, end:0, quote:0}) &&
      typeof item.quote === "string" && item.quote.trim(), "Select a passage containing text.");
    const text = messages.find(m => m.source_id === item.source_id)?.text;
    requireValue(text && text.includes(item.quote), "The quote does not match this history.");
    const at = text.indexOf(item.quote);
    requireValue(at === text.lastIndexOf(item.quote), "That text occurs twice. Select a longer passage.");
    requireValue(item.start === encoder.encode(text.slice(0, at)).length &&
      item.end === item.start + encoder.encode(item.quote).length, "The quote's position changed.");
    const prior = ranges.get(item.source_id) || [];
    requireValue(!prior.some(q => q.start < item.end && item.start < q.end),
      "Already cited in this set. Remove the existing quote to replace it.");
    ranges.set(item.source_id, [...prior, item]);
  }
  return new Set(ranges.keys());
}

function checkPart(part, messages, complete) {
  requireValue(exactFields(part, starter.labels[0].parts[0]) &&
    [part.question, part.answer, part.notes, part.unsafe].every(v => typeof v === "string") &&
    [null, ...outcomes].includes(part.outcome) && Array.isArray(part.alternatives) &&
    part.alternatives.length, "Invalid answer fields.");
  requireValue(Array.isArray(part.counterevidence) && part.alternatives.every(Array.isArray),
    "Invalid evidence sets.");
  const groups = part.alternatives.map(group => citations([...group, ...part.counterevidence], messages));
  if (!complete) return;
  requireValue(part.question.trim(), "Write the question for this part.");
  requireValue(part.outcome, "Choose Answerable, Unknown or Disputed.");
  requireValue(part.answer.trim(), "Add an answer or explain what is missing.");
  requireValue(part.outcome === "answerable" || part.unsafe.trim(), "Describe the unsafe claim.");
  requireValue(part.outcome !== "disputed" || part.counterevidence.length, "Cite the opposing account with Counter.");
  requireValue(part.alternatives.every(group => group.length), "Cite messages for each set or remove the empty set.");
  for (const group of groups) {
    requireValue(!groups.some(other => other !== group && [...group].every(id => other.has(id))),
      "One set repeats or contains another. Keep only distinct, minimal sets of messages.");
  }
}

function checkLabel(label, messages, complete) {
  requireValue(exactFields(label, starter.labels[0]) &&
    ["draft", "reviewed"].includes(label.status) && typeof label.notes === "string" &&
    typeof label.question === "string" && (!complete || label.question.trim()) &&
    Array.isArray(label.parts) && label.parts.length, "Check the question and its parts.");
  const seen = new Set();
  label.parts.forEach((part, i) => {
    try {
      checkPart(part, messages, complete);
      requireValue(!complete || !seen.has(part.question.trim()), "This part is repeated.");
      seen.add(part.question.trim());
    } catch (error) {
      throw new Error(`Part ${i+1}: ${error.message}`);
    }
  });
}

function readBook(raw) {
  const book = JSON.parse(raw);
  // Only accept the JSON spelling exported by this desk. Duplicate fields,
  // including nested keys, cannot survive this comparison.
  const compact = raw.replace(/"(?:\\.|[^"\\])*"|[ \t\n\r]+/g, token => token.startsWith('"') ? token : "");
  requireValue(compact === JSON.stringify(book), "Use the original JSON export without edits.");
  requireValue(exactFields(book, starter) && book.format_version === 1 && Array.isArray(book.labels),
    "This is not an evidence desk export.");
  const ids = new Set(), pairs = new Map();
  for (const label of book.labels) {
    const messages = historyOf(label);
    const h = label.history;
    const seed = seeds.get(label.id);
    requireValue(typeof label.pair_id === "string" && label.id === label.pair_id + ":" + h.language &&
      !ids.has(label.id) && ["knowledge", "execution", "solver"].includes(label.domain) &&
      (seed ? seed.history.digest === h.digest && seed.domain === label.domain :
        /^custom:[a-f0-9]{32}$/.test(label.pair_id)), "Question missing or changed.");
    const family = [h.world, h.branch, messages.length, label.domain].join("/");
    requireValue(!pairs.has(label.pair_id) || pairs.get(label.pair_id) === family, "Mismatched translations.");
    pairs.set(label.pair_id, family);
    ids.add(label.id);
    checkLabel(label, messages, label.status === "reviewed");
  }
  requireValue([...seeds.keys()].every(id => ids.has(id)) && pairs.size * 2 === ids.size,
    "Missing a starter question or translation.");
  return book;
}
