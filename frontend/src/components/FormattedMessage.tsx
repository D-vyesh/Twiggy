import type { ReactNode } from "react";

interface FormattedMessageProps {
  content: string;
}

function renderInline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g);
  return parts.map((segment, idx) => {
    if (segment.startsWith("**") && segment.endsWith("**") && segment.length > 4) {
      return (
        <strong key={idx} className="font-bold text-stone-950 dark:text-white">
          {segment.slice(2, -2)}
        </strong>
      );
    }
    if (segment.startsWith("`") && segment.endsWith("`") && segment.length > 2) {
      return (
        <code
          key={idx}
          className="rounded-md bg-stone-200/75 px-1.5 py-0.5 font-mono text-[12px] font-medium text-stone-800 dark:bg-white/10 dark:text-brand-200"
        >
          {segment.slice(1, -1)}
        </code>
      );
    }
    if (segment.startsWith("*") && segment.endsWith("*") && segment.length > 2) {
      return (
        <em key={idx} className="italic text-stone-700 dark:text-stone-300">
          {segment.slice(1, -1)}
        </em>
      );
    }
    return <span key={idx}>{segment}</span>;
  });
}

export function FormattedMessage({ content }: FormattedMessageProps) {
  if (!content) {
    return null;
  }

  const lines = content.split("\n");
  const blocks: ReactNode[] = [];
  let listItems: { key: number; text: string }[] = [];

  const flushList = () => {
    if (listItems.length === 0) return;
    const current = listItems;
    listItems = [];
    blocks.push(
      <ul key={`list-${current[0].key}`} className="my-1.5 ml-4 list-disc space-y-1">
        {current.map((item) => (
          <li key={item.key} className="leading-relaxed">
            {renderInline(item.text)}
          </li>
        ))}
      </ul>
    );
  };

  lines.forEach((rawLine, index) => {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushList();
      return;
    }

    const bulletMatch = /^([-*•]|\d+\.)\s+(.*)$/.exec(trimmed);
    if (bulletMatch) {
      listItems.push({ key: index, text: bulletMatch[2] });
      return;
    }

    flushList();
    if (trimmed.startsWith("### ")) {
      blocks.push(
        <h4 key={index} className="mt-2 font-bold text-stone-950 dark:text-white">
          {renderInline(trimmed.slice(4))}
        </h4>
      );
    } else if (trimmed.startsWith("## ")) {
      blocks.push(
        <h3 key={index} className="mt-2 text-base font-extrabold text-stone-950 dark:text-white">
          {renderInline(trimmed.slice(3))}
        </h3>
      );
    } else {
      blocks.push(
        <p key={index} className="leading-relaxed">
          {renderInline(trimmed)}
        </p>
      );
    }
  });

  flushList();

  return <div className="space-y-1.5 text-sm">{blocks}</div>;
}
