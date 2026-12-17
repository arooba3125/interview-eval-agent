"""Answer-content scoring with two pretrained Transformers (inference only).

Pipeline for one answer:

1. Segment the transcript into sentences and overlapping two-sentence passages.
2. Relevance: cosine similarity between the question and the answer (bi-encoder embeddings),
   scaled to 0-1 and thresholded with values fitted on SciEntsBank (see calibration.json). An answer
   that states at least half of the core key points also counts as on topic.
3. Key points (from rubrics.json): for each point, retrieve the most similar passages by
   embedding similarity, then run the NLI cross-encoder on (passage, key point). The point is
   covered when P(entailment) reaches the fitted threshold. It is flagged as a possible conflict
   when it is not covered and P(contradiction) reaches its threshold in both directions
   (passage -> point and point -> passage), which removes many one-sided false alarms.
4. Behavioural questions: zero-shot STAR detection, each STAR part matched one-to-one to the
   sentence that entails it most (NLI), so one sentence cannot count for several parts.
5. Completeness = share of core points covered; depth = share of advanced points covered;
   correctness = 1 - share of points contradicted; knowledge level from core and advanced coverage.

The scores describe what was said compared with reference key points. They are estimates from
models and can miss paraphrases or unusual but valid answers.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import itertools  # load loop helper tools
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import re  # load regular expressions, to search for text patterns
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

from ie_models.common.types import AnswerScore, KeyPointResult  # load AnswerScore, KeyPointResult from our own "types" file

from .encoders import load_models  # load load_models from our own "encoders" file

HERE = Path(__file__).resolve().parent  # the folder of this file
RUBRICS_PATH = HERE / "rubrics.json"  # the file with the key points
CALIBRATION_PATH = HERE / "calibration.json"  # the file with the cut-off values
MODEL_CALIBRATION = "answer_calibration.json"  # optional, inside a fine-tuned NLI model's folder
MAX_CHARS = 8000  # use at most this many letters
STAR_THRESHOLD = 0.5  # see the STAR check in models/tests/test_answer_scoring.py and docs/MODELS.md
STAR_DISPLAY = {  # the sentences shown for the STAR parts
    "situation": "You set out the situation or background.",  # for Situation
    "task": "You state your goal, problem or responsibility.",  # for Task
    "action": "You describe what you did.",  # for Action
    "result": "You describe the outcome.",  # for Result
}  # end of STAR_DISPLAY
TOP_K = 3  # compare each key point with the 3 closest parts


class EmptyAnswerError(ValueError):  # our own error type: empty answer error
    """The transcript is missing or empty."""


@dataclass(frozen=True)  # make a simple data class that cannot be changed later
class Calibration:  # all cut-off values
    entailment: float = 0.5  # P(entailment) for a key point to count as stated
    contradiction: float = 0.7  # P(contradiction) to flag a possible conflict
    relevance_threshold: float = 0.5  # cosine similarity: below = possibly off topic
    relevance_low: float = 0.3  # cosine mapped to 0
    relevance_high: float = 0.8  # cosine mapped to 1

    @classmethod  # this function belongs to the class itself
    def load(cls, path: Path = CALIBRATION_PATH, nli_dir: str | Path | None = None) -> "Calibration":  # read the cut-off values
        """Thresholds from calibration.json. A fine-tuned NLI model carries its own entailment and
        contradiction thresholds in <nli_dir>/answer_calibration.json, which take precedence."""
        values: dict[str, float] = {}  # the values found
        for p in (path, Path(nli_dir) / MODEL_CALIBRATION if nli_dir else None):  # first the normal file, then the one of the fine-tuned model
            if p is not None and p.is_file():  # does the file exist?
                data = json.loads(p.read_text(encoding="utf-8")).get("thresholds", {})  # read its values
                values.update({k: float(v) for k, v in data.items() if k in cls.__dataclass_fields__})  # use them; later ones replace earlier ones
        return cls(**values)  # fill in the values


_SECOND_PERSON = [("The speaker ", "You "), (" they ", " you "), (" their ", " your "), (" them", " you")]  # changes "the speaker" into "you"
_IRREGULAR = {"has": "have", "is": "are", "was": "were", "does": "do", "goes": "go"}  # special verb forms
_NOT_VERBS = {"always", "perhaps", "sometimes"}  # words that end in "s" but are not verbs


def _second_person_verb(match: re.Match) -> str:  # correct the verb after "You"
    """'You gives' -> 'You give', 'You applies' -> 'You apply'; other words are kept."""
    verb = match.group(1)  # the verb
    if verb in _IRREGULAR:  # is it a special form?
        verb = _IRREGULAR[verb]  # use the fixed form
    elif verb.endswith("ies"):  # does it end in "ies"?
        verb = verb[:-3] + "y"  # "applies" becomes "apply"
    elif re.search(r"(ss|sh|ch|x|zz)es$", verb):  # does it end in "es" after a hiss sound?
        verb = verb[:-2]  # "fixes" becomes "fix"
    elif verb.endswith("s") and not verb.endswith("ss") and verb not in _NOT_VERBS:  # does it end in a normal "s"?
        verb = verb[:-1]  # "gives" becomes "give"
    return f"You {verb}"  # put it together


def to_second_person(text: str) -> str:  # speak to the user directly
    """'The speaker took steps to fix it.' -> 'You took steps to fix it.' (display only)."""
    if not text.startswith("The speaker "):  # is it not about the speaker?
        return text  # leave it as it is
    for a, b in _SECOND_PERSON:  # go through the replacements
        text = text.replace(a, b)  # replace the words
    return re.sub(r"^You (\w+)", _second_person_verb, text)  # correct the verb as well


def normalise_question(text: str) -> str:  # make a question easy to look up
    return " ".join(text.lower().split()).rstrip("?. ")  # small letters, no extra spaces, no end mark


def load_rubrics(path: Path = RUBRICS_PATH) -> tuple[dict[str, dict], dict[str, str]]:  # read the key points of all questions
    data = json.loads(path.read_text(encoding="utf-8"))  # read the file
    return {normalise_question(q): r for q, r in data["questions"].items()}, data["star"]  # the questions with their points, and the STAR texts


def split_sentences(text: str, max_words: int = 35) -> list[str]:  # split a text into sentences
    """Sentences, with very long run-on sentences cut into chunks of about max_words words."""
    out = []  # collects the sentences
    for sent in re.split(r"(?<=[.!?])\s+", text.strip()):  # split after . ! or ?
        words = sent.split()  # the words of the sentence
        for i in range(0, len(words), max_words):  # cut very long sentences
            chunk = " ".join(words[i : i + max_words])  # join the words of one part
            if len(chunk) > 2:  # is it more than two letters?
                out.append(chunk)  # keep it
    return out  # give back the result


def passages(text: str) -> list[str]:  # the parts of an answer that are compared
    """Single sentences plus consecutive pairs, so a point made across two sentences is found."""
    sents = split_sentences(text)  # single sentences
    pairs = [f"{a} {b}" for a, b in zip(sents, sents[1:])]  # pairs of neighbouring sentences
    return sents + pairs or [text]  # give back both, or the whole text


class AnswerScorer:  # scores answers
    def __init__(self, encoder_dir: str | Path, nli_dir: str | Path, calibration: Calibration | None = None):  # set up the scorer
        self.encoder, self.nli = load_models(encoder_dir, nli_dir)  # load both models
        self.cal = calibration or Calibration.load(nli_dir=nli_dir)  # read the cut-off values
        self.rubrics, self.star = load_rubrics()  # read the key points
        self.model_name = f"{Path(encoder_dir).name} + {Path(nli_dir).name}"  # the names of the models used

    # ---- building blocks -------------------------------------------------------------
    def relevance(self, question: str, answer: str) -> tuple[float, float]:  # how close is the answer to the question?
        """(cosine similarity, scaled 0-1 relevance)."""
        q = self.encoder.encode([question], query=True)[0]  # the number list of the question
        a = self.encoder.encode([answer])[0]  # the number list of the answer
        cos = float(q @ a)  # the closeness of both
        lo, hi = self.cal.relevance_low, self.cal.relevance_high  # the values that become 0 and 1
        return cos, float(np.clip((cos - lo) / (hi - lo), 0.0, 1.0))  # the closeness, also scaled from 0 to 1

    def check_points(self, points: list[tuple[str, str]], answer: str, top_k: int = TOP_K) -> list[KeyPointResult]:  # check all key points
        """NLI check of each (text, level) point against its most similar answer passages."""
        if not points:  # are there no points?
            return []  # give back an empty list
        psg = passages(answer)  # the parts of the answer
        single = set(split_sentences(answer))  # the single sentences
        p_emb = self.encoder.encode(psg)  # the number lists of the parts
        k_emb = self.encoder.encode([t for t, _ in points], query=True)  # the number lists of the key points
        sims = k_emb @ p_emb.T  # points x passages
        premises, hyps, owner, used = [], [], [], []  # the pairs to compare, and which point they belong to
        for i, (text, _) in enumerate(points):  # go through the key points
            cands = [psg[j] for j in np.argsort(-sims[i])[:top_k]]  # the 3 closest answer parts
            premises += cands  # the answer side of the pairs
            hyps += [text] * len(cands)  # the key point side of the pairs
            owner += [i] * len(cands)  # remember the number of the point
            used.append(cands)  # remember the parts
        probs = self.nli.predict(premises, hyps)  # let the model compare all pairs
        owner_arr = np.array(owner)  # as a number array

        # Reverse direction only for pairs that look contradictory (cheap, few pairs).
        suspect = [n for n in range(len(premises)) if probs[n, 2] >= self.cal.contradiction]  # the pairs that look contradictory
        reverse = np.zeros(len(premises))  # chances for the other direction, starting at zero
        if suspect:  # are there any?
            rev = self.nli.predict([hyps[n] for n in suspect], [premises[n] for n in suspect])  # compare them the other way round
            reverse[suspect] = rev[:, 2]  # save the chances
        two_way = np.minimum(probs[:, 2], reverse)  # a conflict must hold in both directions

        results = []  # collects the results
        for i, (text, level) in enumerate(points):  # go through the key points
            rows = np.where(owner_arr == i)[0]  # the pairs of this point
            ent, con = probs[rows, 0], two_way[rows]  # chances for "states it" and "contradicts it"
            covered = float(ent.max()) >= self.cal.entailment  # covered if the best chance reaches the cut-off
            conflict = not covered and float(con.max()) >= self.cal.contradiction  # conflict if not covered and the chance is high enough
            score = con if conflict else ent  # the chances that matter for the proof text
            threshold = self.cal.contradiction if conflict else self.cal.entailment  # the cut-off that was used
            # Quote one sentence when a single sentence is enough on its own; else the best passage.
            singles = [n for n, c in enumerate(used[i]) if c in single and score[n] >= threshold]  # single sentences that are enough alone
            best = max(singles, key=lambda n: score[n]) if singles else int(score.argmax())  # the best sentence, or else the best part
            evidence = used[i][best] if (covered or conflict) else ""  # the proof text
            results.append(KeyPointResult(text, level, covered, round(float(ent.max()), 4),  # save the result
                                          round(float(con.max()), 4), conflict, evidence, to_second_person(text)))  # with chances, proof and the text to show
        return results  # give back all results

    def star_parts(self, answer: str) -> list[KeyPointResult]:  # find the STAR (Situation, Task, Action, Result) parts
        """Zero-shot STAR detection. Every sentence is tested against the four STAR descriptions
        with NLI, then sentences and parts are matched one-to-one: each part gets a different sentence,
        and only one that entails it (>= threshold). So one
        sentence can never count for several parts."""
        sents = split_sentences(answer)  # the sentences of the answer
        names = list(self.star)  # the names of the four parts
        hyps = [self.star[n] for n in names]  # the texts that describe them
        probs = self.nli.predict([s for s in sents for _ in hyps], hyps * len(sents))[:, 0].reshape(len(sents), len(hyps))  # compare every sentence with every part
        # Exact assignment: each part's top candidate sentences (or none); keep the combination with
        # the most parts matched to distinct sentences, then the highest total entailment.
        options = [[i for i in np.argsort(-probs[:, j])[:4] if probs[i, j] >= STAR_THRESHOLD] + [None]  # the best sentences for each part, or none
                   for j in range(len(names))]  # for all four parts
        best_key, match = (-1, -1.0), {}  # the best solution so far
        for combo in itertools.product(*options):  # try every combination
            chosen = [i for i in combo if i is not None]  # the sentences used in it
            if len(chosen) != len(set(chosen)):  # is one sentence used twice?
                continue  # skip to the next one
            key = (len(chosen), float(sum(probs[i, j] for j, i in enumerate(combo) if i is not None)))  # more parts first, then higher chances
            if key > best_key:  # is it better?
                best_key, match = key, {j: i for j, i in enumerate(combo) if i is not None}  # remember it
        out = []  # collects the results
        for j, name in enumerate(names):  # go through the parts
            i = match.get(j)  # its sentence, if any
            out.append(KeyPointResult(STAR_DISPLAY[name], "star", i is not None, round(float(probs[:, j].max()), 4),  # save if the part was found
                                      0.0, False, sents[i] if i is not None else "", STAR_DISPLAY[name]))  # and the sentence
        return out  # give back the result

    # ---- full score ---------------------------------------------------------------------
    def score(self, question: str, transcript: str, rubric: dict | None = None) -> AnswerScore:  # score a whole answer
        """`rubric` ({kind, core, advanced}) is used when given, for questions that are not in
        rubrics.json (for example generated ones); otherwise it is looked up by the question text.
        With `follow_up: true` in it, the STAR structure, the knowledge level and the on-topic check are
        left out: a follow-up asks for one part of a story or topic, and good short replies to one have
        about the same similarity to the question (0.34 to 0.53) as unrelated ones (up to 0.36)."""
        answer = " ".join(str(transcript or "").split())[:MAX_CHARS]  # clean the answer and cut it
        if not answer:  # is it empty?
            raise EmptyAnswerError("The transcript is empty: there is no answer to score.")  # stop with this error: empty answer
        question = " ".join(str(question or "").split())  # clean the question
        cos, rel = self.relevance(question, answer)  # how close is the answer to the question?
        on_topic = cos >= self.cal.relevance_threshold  # is it close enough?
        rubric = valid_rubric(rubric) or self.rubrics.get(normalise_question(question))  # the given key points, or the ones from the file
        if rubric is None:  # are there none?
            return AnswerScore(kind="unknown", relevance=round(rel, 3), on_topic=on_topic, model=self.model_name)  # give back only the closeness

        points = [(t, "core") for t in rubric["core"]] + [(t, "advanced") for t in rubric.get("advanced", [])]  # all points with their level
        key_points = self.check_points(points, answer)  # check them
        star = self.star_parts(answer) if rubric["kind"] == "behavioural" and not rubric.get("follow_up") else []  # look for STAR parts in behavioural answers

        core = [k for k in key_points if k.level == "core"]  # the main points
        adv = [k for k in key_points if k.level == "advanced"]  # the extra points
        completeness = sum(k.covered for k in core) / len(core)  # the share of main points covered
        # Stating most of the key points is direct evidence the answer is on topic, even when the
        # wording is far from the question's (common for personal stories).
        on_topic = on_topic or completeness >= 0.5  # half of the main points also proves it is on topic
        depth = sum(k.covered for k in adv) / len(adv) if adv else 0.0  # the share of extra points covered
        correctness = 1 - sum(k.conflict for k in key_points) / len(key_points)  # the share of points without a conflict
        level = None  # no level yet
        if rubric["kind"] == "technical" and not rubric.get("follow_up"):  # is it a normal technical question?
            level = knowledge_level(completeness, depth, on_topic)  # estimate the level
        return AnswerScore(  # give back everything
            kind=rubric["kind"], relevance=round(rel, 3), on_topic=None if rubric.get("follow_up") else on_topic,  # type, closeness and topic check
            completeness=round(completeness, 3), depth=round(depth, 3), correctness=round(correctness, 3),  # the three rounded shares
            knowledge_level=level, key_points=key_points, star=star, model=self.model_name,  # level, points, STAR parts and model names
        )  # end of the returned result


def valid_rubric(rubric: dict | None) -> dict | None:  # check key points that were sent to us
    """A supplied rubric in the rubrics.json format, cleaned; None when it is missing or unusable."""
    if not isinstance(rubric, dict) or rubric.get("kind") not in ("technical", "behavioural"):  # do they have the wrong form?
        return None  # give back nothing
    clean = lambda xs: [" ".join(str(x).split())[:300] for x in (xs or []) if str(x).strip()][:8]  # noqa: E731
    core = clean(rubric.get("core"))  # clean the main points
    if not core:  # are none left?
        return None  # give back nothing
    out = {"kind": rubric["kind"], "core": core, "advanced": clean(rubric.get("advanced"))}  # the cleaned key points
    if rubric.get("follow_up") is True:  # is it a follow-up question?
        out["follow_up"] = True  # remember that
    return out  # give back the result


def knowledge_level(completeness: float, depth: float, on_topic: bool) -> str:  # estimate the knowledge level
    """Estimated from coverage of the reference key points (not a test of the person)."""
    if not on_topic or completeness < 0.25:  # off topic, or almost nothing covered?
        return "limited"  # the lowest level
    if completeness >= 0.75 and depth >= 0.5:  # most main points and half of the extra points?
        return "advanced"  # the highest level
    if completeness >= 0.5:  # at least half of the main points?
        return "intermediate"  # the third level
    return "basic"  # otherwise the second level


@lru_cache(maxsize=2)  # keep the scorer for the next time
def _scorer(encoder_dir: str, nli_dir: str) -> AnswerScorer:  # make a scorer
    return AnswerScorer(encoder_dir, nli_dir)  # load it


def load_scorer(encoder_dir: str | Path, nli_dir: str | Path) -> AnswerScorer:  # get the scorer
    return _scorer(str(Path(encoder_dir).resolve()), str(Path(nli_dir).resolve()))  # use full folder paths


def score_answer(question: str, transcript: str, encoder_dir: str | Path, nli_dir: str | Path,  # the function the server calls
                 rubric: dict | None = None) -> AnswerScore:  # key points are optional
    """Score one answer; suggestions are added from the result (ie_models.feedback)."""
    from ie_models.feedback import build_suggestions  # load build_suggestions from our own "feedback" file

    if not str(transcript or "").strip():  # reject before loading the models
        raise EmptyAnswerError("The transcript is empty: there is no answer to score.")  # stop with this error: empty answer
    result = load_scorer(encoder_dir, nli_dir).score(question, transcript, rubric)  # score the answer
    result.suggestions = build_suggestions(result)  # add the tips
    return result  # give back the result
