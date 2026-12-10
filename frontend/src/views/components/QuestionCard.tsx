import type { Question } from "../../domain/types";

export default function QuestionCard({ question }: { question: Question }) {
  return (
    <section className="card question-card" aria-labelledby="question-text">
      <p className="eyebrow">{question.topic}</p>
      <h2 id="question-text" className="question-card__text">
        {question.text}
      </h2>
      {question.reason && (
        <p className="question-card__reason">
          <span className="question-card__reason-label">
            {question.source === "gemini" ? "Based on your CV:" : "Matched to your text:"}
          </span>{" "}
          “{question.reason}”
        </p>
      )}
      <p className="question-card__hint">Aim for 1–2 minutes.</p>
    </section>
  );
}
