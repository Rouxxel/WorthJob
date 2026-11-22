/**
 * Minimal fake DOM for render.js tests: elements store textContent as plain
 * text and have NO innerHTML, so any attempt to parse HTML would fail loudly.
 */
class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = {};
    this.className = '';
    this._text = '';
  }

  set textContent(value) {
    this._text = String(value);
    this.children = [];
  }

  get textContent() {
    return this._text + this.children.map((child) => child.textContent).join('');
  }

  appendChild(child) {
    this.children.push(child);
    return child;
  }

  replaceChildren(...nodes) {
    this.children = [...nodes];
    this._text = '';
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }

  /** Depth-first list of all descendants (including this element). */
  all() {
    return [this, ...this.children.flatMap((child) => child.all())];
  }
}

export function createDocument() {
  return { createElement: (tag) => new FakeElement(tag) };
}
