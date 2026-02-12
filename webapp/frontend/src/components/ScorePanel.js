import React, { useState } from "react";

function scoreColor(value, name) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") {
    if (name === "task_adherence") {
      if (value >= 0.8) return "high";
      return "low";
    }
    if (value >= 4) return "high";
    if (value >= 2.5) return "mid";
    return "low";
  }
  return "";
}

function ScoreCard({ entry, index }) {
  const [expanded, setExpanded] = useState(null);

  const { scoringStatus, scores, scoreDetails, query } = entry;

  return (
    <div className="score-card">
      <div className="score-card-header">
        <span className="score-card-turn">Turn {index + 1}</span>
        <span className={`score-card-status ${scoringStatus}`}>
          {scoringStatus === "pending"
            ? "⏳ Scoring…"
            : scoringStatus === "complete"
              ? "✓ Scored"
              : "✗ Error"}
        </span>
      </div>

      <div className="score-card-query" title={query}>
        {query}
      </div>

      {scoringStatus === "pending" && (
        <div className="thinking-indicator" style={{ padding: "4px 0" }}>
          <span />
          <span />
          <span />
        </div>
      )}

      {scoringStatus === "complete" && scores && (
        <div className="score-metrics">
          {Object.entries(scores).map(([name, value]) => {
            const detail = scoreDetails?.[name];
            const isExpanded = expanded === name;

            return (
              <div key={name} style={{ width: "100%" }}>
                <div
                  className="score-metric"
                  style={{ cursor: detail?.reason ? "pointer" : "default" }}
                  onClick={() =>
                    detail?.reason && setExpanded(isExpanded ? null : name)
                  }
                >
                  <span className="score-metric-name">{name}</span>
                  <span
                    className={`score-metric-value ${scoreColor(value, name)}`}
                  >
                    {value !== null && value !== undefined
                      ? typeof value === "number"
                        ? value.toFixed(1)
                        : value
                      : "—"}
                  </span>
                  {detail?.result && (
                    <span
                      className={`score-metric-result ${
                        detail.result === "pass" ? "pass" : "fail"
                      }`}
                    >
                      {detail.result}
                    </span>
                  )}
                </div>
                {isExpanded && detail?.reason && (
                  <div className="score-detail-reason">{detail.reason}</div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {scoringStatus === "error" && scoreDetails?.error && (
        <div className="score-detail-reason" style={{ color: "#f87171" }}>
          {scoreDetails.error}
        </div>
      )}
    </div>
  );
}

export default function ScorePanel({ entries }) {
  return (
    <div className="score-pane">
      <div className="score-header">
        <h2>Evaluation Scores</h2>
        <p>Per-response quality metrics</p>
      </div>

      <div className="score-list">
        {entries.length === 0 ? (
          <div className="score-empty">
            Scores will appear here after each agent response.
          </div>
        ) : (
          entries.map((entry, i) => (
            <ScoreCard key={entry.turnId} entry={entry} index={i} />
          ))
        )}
      </div>
    </div>
  );
}
