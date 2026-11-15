// ============================================================================
// slots: named places where an optional feature adds a little HTML or a step, without the page knowing which feature it is.
// A page writes ${slot("setup.top", u)} in its template; a feature module calls addSlot("setup.top", u => "<div>...</div>").
// With no feature registered a slot is the empty string, so the page is exactly what it was. This file imports nothing, so
// any module may use it. The features that use it are in js/newuser/ (one file per feature; see newuser/index.js).
// ============================================================================
const reg = new Map();
/** Register `fn` at the named place. Order is the order of registration. */
export const addSlot = (name, fn) => { if (!reg.has(name)) reg.set(name, []); reg.get(name).push(fn); };
/** HTML from every feature at this place, joined. A feature that throws contributes nothing and never takes the page down. */
export const slot = (name, ...a) => (reg.get(name) || []).map(f => { try { return f(...a) || ""; } catch (e) { console.error(e); return ""; } }).join("");
/** The first non-empty answer at this place, or null: for a single value (a sentence, a label) a feature may supply. */
export const first = (name, ...a) => { for (const f of reg.get(name) || []) { try { const v = f(...a); if (v != null && v !== "") return v; } catch (e) { console.error(e); } } return null; };
/** Call every feature at this place (they change what they are given, or act). */
export const each = (name, ...a) => { for (const f of reg.get(name) || []) { try { f(...a); } catch (e) { console.error(e); } } };
/** Steps that may each say no: resolves false as soon as one returns false, so the caller stops. */
export const run = async (name, ...a) => { for (const f of reg.get(name) || []) { if ((await f(...a)) === false) return false; } return true; };
