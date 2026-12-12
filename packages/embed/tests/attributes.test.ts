import { JSDOM } from "jsdom";
import { describe, expect, it } from "vitest";
import {
  dataAttributeSelector,
  hasDataAttribute,
  readDataAttribute,
} from "../src/attributes.js";

function element(markup: string): Element {
  const dom = new JSDOM(`<!DOCTYPE html><body>${markup}</body>`);
  return dom.window.document.body.firstElementChild as Element;
}

describe("data attributes", () => {
  it("reads an input attribute", () => {
    expect(
      readDataAttribute(element(`<p data-babulus-voice="b"></p>`), "voice"),
    ).toBe("b");
    expect(readDataAttribute(element(`<p></p>`), "voice")).toBeNull();
  });

  it("detects presence", () => {
    expect(
      hasDataAttribute(element(`<p data-babulus-break></p>`), "break"),
    ).toBe(true);
    expect(hasDataAttribute(element(`<p></p>`), "break")).toBe(false);
  });

  it("builds a selector", () => {
    expect(dataAttributeSelector("ignore")).toBe("[data-babulus-ignore]");
  });
});
