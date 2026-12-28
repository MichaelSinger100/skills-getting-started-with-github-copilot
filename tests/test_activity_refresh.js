const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../src/static/app.js"), "utf8");

function setup(responses) {
  const calls = [];
  const errors = [];
  const handlers = {};

  function element() {
    return {
      children: [],
      classList: { add() {}, remove() {} },
      set innerHTML(value) {
        this.html = value;
        this.children = [];
      },
      get innerHTML() { return this.html; },
      appendChild(child) { this.children.push(child); },
      addEventListener(event, callback) { handlers[event] = callback; },
    };
  }

  const elements = {
    "activities-list": element(),
    activity: element(),
    "signup-form": element(),
    message: element(),
    email: element(),
  };
  const select = elements.activity;
  select.children.push({ value: "", textContent: "-- Select an activity --" });
  Object.defineProperty(select, "options", { get() { return this.children; } });
  select.replaceChildren = function (...children) { this.children = children; };
  elements["signup-form"].reset = () => {
    elements.email.value = "";
    select.value = "";
  };

  vm.runInNewContext(script, {
    document: {
      getElementById: (id) => elements[id],
      createElement: element,
      addEventListener: (event, callback) => callback(),
    },
    fetch: async (url, options) => {
      calls.push({ url, options });
      const response = responses.shift();
      assert.ok(response, `Unexpected request: ${url}`);
      return response;
    },
    console: { error: (...args) => errors.push(args) },
    setTimeout() {},
  });

  return { elements, handlers, calls, errors };
}

function response(data, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => data };
}

function activities(participants) {
  return {
    "Chess Club": {
      description: "Chess",
      schedule: "Fridays",
      max_participants: 3,
      participants,
    },
  };
}

test("successful signup refreshes cards and availability without duplicating options", async () => {
  const app = setup([
    response(activities(["first@school.edu"])),
    response({ message: "Signed up" }),
    response(activities(["first@school.edu", "new@school.edu"])),
  ]);
  await new Promise(setImmediate);
  app.elements.email.value = "new@school.edu";
  app.elements.activity.value = "Chess Club";

  await app.handlers.submit({ preventDefault() {} });

  assert.equal(app.calls.length, 3);
  assert.equal(app.calls[2].url, "/activities");
  assert.match(app.elements["activities-list"].children[0].innerHTML, /new@school\.edu/);
  assert.match(app.elements["activities-list"].children[0].innerHTML, /1 spots left/);
  assert.equal(app.elements.activity.options.length, 2);
  assert.equal(app.elements.message.textContent, "Signed up");
});

test("failed signup displays the error without refreshing activities", async () => {
  const app = setup([
    response(activities(["first@school.edu"])),
    response({ detail: "Activity is full" }, 400),
  ]);
  await new Promise(setImmediate);
  app.elements.email.value = "new@school.edu";
  app.elements.activity.value = "Chess Club";

  await app.handlers.submit({ preventDefault() {} });

  assert.equal(app.calls.length, 2);
  assert.equal(app.elements.message.textContent, "Activity is full");
  assert.equal(app.elements.message.className, "error");
});

test("failed refresh reports an error without misreporting signup failure", async () => {
  const app = setup([
    response(activities([])),
    response({ message: "Signed up" }),
    response({ detail: "Unavailable" }, 503),
  ]);
  await new Promise(setImmediate);
  app.elements.email.value = "new@school.edu";
  app.elements.activity.value = "Chess Club";

  await app.handlers.submit({ preventDefault() {} });

  assert.match(app.elements["activities-list"].innerHTML, /Failed to load activities/);
  assert.equal(app.elements.message.textContent, "Signed up");
  assert.equal(app.errors.length, 1);
});
