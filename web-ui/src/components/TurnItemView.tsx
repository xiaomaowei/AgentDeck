import React, { useState } from 'react';
import { TurnItem } from '../types/dashboard';
import { SafeMarkdown } from './SafeMarkdown';

interface TurnItemViewProps {
  item: TurnItem;
}

export const TurnItemView: React.FC<TurnItemViewProps> = ({ item }) => {
  const [isOpen, setIsOpen] = useState(item.phase === 'running');

  if (item.kind === 'commentary') {
    return (
      <div className="turn-item turn-commentary">
        <SafeMarkdown content={item.content || item.label} />
      </div>
    );
  }

  if (item.kind === 'final') {
    return (
      <div className="turn-item turn-final" role="region" aria-label="最終答案">
        <div className="final-header">
          <span className="final-badge">✓ 最終答案</span>
          <span className="final-timestamp">{item.timestamp}</span>
        </div>
        <div className="final-body">
          <SafeMarkdown content={item.content || item.label} />
        </div>
      </div>
    );
  }

  if (item.kind === 'approval') {
    return (
      <div className="turn-item turn-approval" role="alert">
        <div className="approval-header">
          <span className="approval-badge">⚠️ 需要確認</span>
          <span className="approval-timestamp">{item.timestamp}</span>
        </div>
        <div className="approval-label">{item.label}</div>
        {item.content && <div className="approval-content">{item.content}</div>}
      </div>
    );
  }

  // item.kind === 'tool' (Collapsible tool activity)
  const phaseLabel =
    item.phase === 'running'
      ? '執行中'
      : item.phase === 'completed'
      ? '已完成'
      : item.phase === 'waiting'
      ? '等待中'
      : '已傳送';

  const contentId = `tool-content-${item.id}`;

  return (
    <div className={`turn-item turn-tool ${item.phase}`}>
      <button
        type="button"
        className="tool-summary-bar"
        onClick={() => setIsOpen(!isOpen)}
        aria-expanded={isOpen}
        aria-controls={contentId}
        aria-label={`工具活動: ${item.label} (${phaseLabel})`}
      >
        <span className="tool-toggle-icon" aria-hidden="true">
          {isOpen ? '▼' : '▶'}
        </span>
        <span className="tool-icon" aria-hidden="true">🛠️</span>
        <span className="tool-label">{item.label}</span>
        <span className={`phase-badge phase-${item.phase}`}>{phaseLabel}</span>
      </button>

      {isOpen && (
        <div id={contentId} className="tool-details-body">
          {item.content ? (
            <pre className="tool-content-pre">
              <code>{item.content}</code>
            </pre>
          ) : (
            <div className="tool-no-content">無詳細輸出</div>
          )}
        </div>
      )}
    </div>
  );
};
