import type { DeliveryMetric, QuestionResult } from "./types"; // load the types DeliveryMetric, QuestionResult from our own "types" file

// Answer-quality scoring (relevance, accuracy, completeness) is not implemented, so there are
// no score helpers here. Only formatting and aggregation of live measurements.

export function formatDuration(totalSeconds: number): string { // turn seconds into text like 2:05
  const s = Math.max(0, Math.round(totalSeconds)); // a whole number, never below zero
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; // minutes, then seconds with two digits
} // end of formatDuration function

/** Measured numeric values of one delivery signal across answers (skips "could not calculate"). */
export function measuredValues(results: QuestionResult[], signal: DeliveryMetric["signal"]): number[] { // get all measured values of one signal
  return results // start with the answers
    .map((r) => r.measured_delivery?.metrics.find((m) => m.signal === signal && m.status === "measured")?.value) // the value, only if it was really measured
    .filter((v): v is number => typeof v === "number"); // keep only numbers
} // end of measuredValues function

/** Pitch range of one answer in semitones, or null when it was not measured. */
export function pitchRange(r: QuestionResult): number | null { // how much the voice goes up and down
  const m = r.measured_delivery?.metrics.find((x) => x.signal === "pitch" && x.status === "measured"); // find the measured pitch
  const range = m?.details.range_st; // its range in semitones
  return typeof range === "number" ? range : null; // give the number, or null
} // end of pitchRange function

export interface DeliveryOverview { // a summary of how the user spoke
  measuredAnswers: number; // how many answers were measured
  averagePace: number | null; // average words per minute
  longPauses: number | null; // total long pauses
  fillerWords: number | null; // total filler words
} // end of DeliveryOverview

/** Totals and averages over the answers that were actually measured. */
export function deliveryOverview(results: QuestionResult[]): DeliveryOverview { // make that summary
  const paces = measuredValues(results, "speaking_pace"); // all speaking speeds
  const pauses = measuredValues(results, "long_pauses"); // all numbers of long pauses
  const fillers = measuredValues(results, "filler_words"); // all numbers of fillers
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0); // helper that adds numbers
  return { // give back these values
    measuredAnswers: results.filter((r) => r.measured_delivery?.metrics.some((m) => m.status === "measured")).length, // count answers with at least one measurement
    averagePace: paces.length ? Math.round(sum(paces) / paces.length) : null, // average speed, or null
    longPauses: pauses.length ? sum(pauses) : null, // total pauses, or null
    fillerWords: fillers.length ? sum(fillers) : null, // total fillers, or null
  }; // end of the returned result
} // end of deliveryOverview function
