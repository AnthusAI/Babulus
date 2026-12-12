/** Input attributes accepted on the embed script, the content root and the elements inside it. */
const ATTRIBUTE_PREFIX = "data-babulus-";

/** Read an input attribute by its suffix, e.g. `voice` for `data-babulus-voice`. */
export function readDataAttribute(
  element: Element,
  suffix: string,
): string | null {
  return element.getAttribute(ATTRIBUTE_PREFIX + suffix);
}

/** Whether an input attribute is present. */
export function hasDataAttribute(element: Element, suffix: string): boolean {
  return element.hasAttribute(ATTRIBUTE_PREFIX + suffix);
}

/** A CSS selector matching an element that carries an input attribute. */
export function dataAttributeSelector(suffix: string): string {
  return `[${ATTRIBUTE_PREFIX}${suffix}]`;
}
