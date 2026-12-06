"use strict";
const readline = require("node:readline");
const {createFixture} = require("./static/fixture-core.js");

let fixture;
const input = readline.createInterface({input:process.stdin, crlfDelay:Infinity});
input.on("line", line => {
  try {
    const message = JSON.parse(line);
    let result;
    switch (message.method) {
      case "load": {
        const params = new URLSearchParams(message.path.slice(2));
        const state = new Map();
        fixture = createFixture({
          family:Number(params.get("family")), variant:Number(params.get("variant")),
          faulty:params.get("faulty") === "1", workflow:params.get("workflow"),
        }, {removeItem:key=>state.delete(key), setItem:(key,value)=>state.set(key,value),
            getItem:key=>state.get(key)});
        result = true;
        break;
      }
      case "observe":
        result = fixture.observe();
        break;
      case "perform":
        fixture.perform(message.key, message.kind, message.value);
        result = true;
        break;
      default:
        throw new Error("Unknown fixture command.");
    }
    process.stdout.write(JSON.stringify({result}) + "\n");
  } catch (error) {
    process.stdout.write(JSON.stringify({error:error.message}) + "\n");
  }
});
