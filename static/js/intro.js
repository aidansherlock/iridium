// The intro is a video that a plain script plays and removes (introplay.js). This module only lets the app wait for it.
/** Resolves once the intro video has left (or at once when there is none): dialogs and focus changes wait for it. */
export const introDone = () => window.irIntroDone || Promise.resolve();
/** Resolves as the intro video begins to leave (or at once when there is none): the first-run dialog opens then, so the desk is never shown bare first. */
export const introLeaving = () => window.irIntroLeaving || introDone();
