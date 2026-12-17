// Which text-emotion results are shown in the interview feedback, and the suggestions tied to them.
//
// The GoEmotions model scores 28 labels. Most are noise for interview practice, so the main
// feedback shows only labels on this allowlist, only when they reach the model's own detection
// threshold, and at most MAX_DISPLAYED_EMOTIONS of them. The full output stays available under
// "Technical details".
//
// To change what is shown, edit RELEVANT_EMOTIONS (and give each label a suggestion below).
// Labels keep the model's names: they describe emotional *wording* in the transcript and are
// never renamed as confidence, anxiety, passion or knowledge.

import type { TextEmotionResult } from "./types"; // load the type TextEmotionResult from our own "types" file

export interface EmotionRule { // what is stored for each emotion we show
  /** Shown in the feedback, the model's label with a capital letter. */
  display: string; // the name shown to the user
  /** Why it is on the allowlist (documentation only, not shown as a verdict). */
  group: "tone of the wording" | "engagement in the wording" | "neutral wording"; // the group this emotion belongs to
  /**
   * Shown when this label is displayed. Cautious wording about the *words*, never about the
   * candidate's feelings or personality.
   */
  suggestion: string; // the advice shown with this emotion
} // end of EmotionRule

export const RELEVANT_EMOTIONS: Record<string, EmotionRule> = { // the list of emotions that may be shown
  approval: { // rule for approval
    display: "Approval", // name on the screen
    group: "tone of the wording", // its group
    suggestion: "Your wording may sound agreeable. You could try pairing agreement with a specific reason or example.", // its advice
  }, // end of approval
  optimism: { // rule for optimism
    display: "Optimism", // name on the screen
    group: "tone of the wording", // its group
    suggestion: // its advice is on the next line
      "Your wording may sound hopeful about outcomes. You could try backing that up with a concrete result or measure.", // the advice text
  }, // end of optimism
  nervousness: { // rule for nervousness
    display: "Nervousness", // name on the screen
    group: "tone of the wording", // its group
    suggestion: // its advice is on the next line
      "Some of your wording may sound uncertain. You could try stating your main point plainly before adding caveats.", // the advice text
  }, // end of nervousness
  admiration: { // rule for admiration
    display: "Admiration", // name on the screen
    group: "engagement in the wording", // its group
    suggestion: // its advice is on the next line
      "Your wording may sound appreciative of others. You could try also making your own part in the work clear.", // the advice text
  }, // end of admiration
  curiosity: { // rule for curiosity
    display: "Curiosity", // name on the screen
    group: "engagement in the wording", // its group
    suggestion: // its advice is on the next line
      "Your wording may sound inquisitive. You could try making sure each question you raise leads to an answer or next step.", // the advice text
  }, // end of curiosity
  excitement: { // rule for excitement
    display: "Excitement", // name on the screen
    group: "engagement in the wording", // its group
    suggestion: "Your wording may sound enthusiastic. You could try pairing that energy with specific details.", // its advice
  }, // end of excitement
  gratitude: { // rule for gratitude
    display: "Gratitude", // name on the screen
    group: "engagement in the wording", // its group
    suggestion: // its advice is on the next line
      "Your wording includes thanks. You could try keeping it brief and moving quickly to the substance of the answer.", // the advice text
  }, // end of gratitude
  neutral: { // rule for neutral wording
    display: "Neutral", // name on the screen
    group: "neutral wording", // its group
    suggestion: // its advice is on the next line
      "Your wording may read as neutral and factual. You could try adding a short example to make the answer easier to remember.", // the advice text
  }, // end of neutral
}; // end of RELEVANT_EMOTIONS

export const MAX_DISPLAYED_EMOTIONS = 3; // show at most three emotions

export const NO_SIGNAL_TEXT = "No clear emotion signal detected."; // text when no emotion was found
export const NO_SUGGESTION_TEXT = "No emotion-based suggestion is available for this answer."; // text when there is no advice

/** The model's detection threshold for one label (per-label when available). */
export function thresholdFor(result: TextEmotionResult, label: string): number { // find the cut-off of one emotion
  return result.thresholds?.[label] ?? result.threshold; // its own cut-off, or the general one
} // end of thresholdFor function

export interface DisplayedEmotion { // one emotion ready for the screen
  label: string; // the name the model uses
  display: string; // the name shown to the user
  score: number; // how sure the model is (0 to 1)
} // end of DisplayedEmotion

/**
 * Allowlisted labels at or above the model's detection threshold, highest first, at most
 * MAX_DISPLAYED_EMOTIONS. Labels below the threshold are never shown or used.
 */
export function selectDisplayedEmotions(result: TextEmotionResult): DisplayedEmotion[] { // choose which emotions to show
  return Object.entries(result.scores) // take all emotions with their scores
    .filter(([label, score]) => label in RELEVANT_EMOTIONS && score >= thresholdFor(result, label)) // keep only allowed ones above their cut-off
    .sort((a, b) => b[1] - a[1]) // highest score first
    .slice(0, MAX_DISPLAYED_EMOTIONS) // keep only the first three
    .map(([label, score]) => ({ label, display: RELEVANT_EMOTIONS[label].display, score })); // turn each into the form for the screen
} // end of selectDisplayedEmotions function

/** One suggestion per displayed label, from the mapping above. Empty when nothing is displayed. */
export function suggestionsFor(displayed: DisplayedEmotion[]): string[] { // get the advice for the shown emotions
  return displayed.map((e) => RELEVANT_EMOTIONS[e.label].suggestion); // look up one advice for each emotion
} // end of suggestionsFor function
