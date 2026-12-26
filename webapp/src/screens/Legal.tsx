import { useEffect, useState, type ReactNode } from "react";
import { ErrorState } from "@/components/kit/error-state";
import { Button } from "@/components/kit/tactile-button";
import { errorMessage, type ScreenProps } from "./common";

export type LegalDoc = "tos" | "privacy";
export type LegalProps = ScreenProps & { doc: LegalDoc };

type Block = { kind: "heading"; level: 1 | 2 | 3; text: string } | { kind: "list"; items: string[] } | { kind: "paragraph"; text: string };

// Deliberately small markdown subset (headings, bullet lists, paragraphs). Everything is rendered as text nodes.
export function parseMarkdown(source: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];
  let list: string[] | null = null;

  const flush = () => {
    if (paragraph.length) blocks.push({ kind: "paragraph", text: paragraph.join(" ") });
    paragraph = [];
    if (list) blocks.push({ kind: "list", items: list });
    list = null;
  };

  for (const raw of source.split("\n")) {
    const line = raw.trim();
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    const item = /^[-*]\s+(.*)$/.exec(line);
    if (!line) {
      flush();
    } else if (heading) {
      flush();
      blocks.push({ kind: "heading", level: heading[1].length as 1 | 2 | 3, text: heading[2] });
    } else if (item) {
      if (paragraph.length) flush();
      list ??= [];
      list.push(item[1]);
    } else {
      if (list) flush();
      paragraph.push(line);
    }
  }
  flush();
  return blocks;
}

function renderBlock(block: Block, index: number): ReactNode {
  if (block.kind === "heading") {
    const className = block.level === 1 ? "text-2xl font-semibold" : "text-lg font-semibold mt-2";
    if (block.level === 1) return <h1 key={index} className={className}>{block.text}</h1>;
    if (block.level === 2) return <h2 key={index} className={className}>{block.text}</h2>;
    return <h3 key={index} className={className}>{block.text}</h3>;
  }
  if (block.kind === "list") {
    return (
      <ul key={index} className="list-disc space-y-1 pl-5 text-sm">
        {block.items.map((text, i) => (
          <li key={i}>{text}</li>
        ))}
      </ul>
    );
  }
  return <p key={index} className="text-sm leading-relaxed">{block.text}</p>;
}

export default function Legal({ api, t, me, doc }: LegalProps) {
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    setMarkdown(null);
    setError(null);
    api
      .getLegal(doc, me.locale)
      .then((res) => {
        if (alive) setMarkdown(res.markdown);
      })
      .catch((err: unknown) => {
        if (alive) setError(errorMessage(t, err));
      });
    return () => {
      alive = false;
    };
  }, [api, t, doc, me.locale, attempt]);

  const backHref = me.verified ? "#/profile" : "#/onboarding";

  return (
    <section className="flex flex-col gap-5 px-5 pb-10 pt-6">
      <a href={backHref} className="text-sm text-muted-foreground">
        {t("common.back")}
      </a>

      {error ? (
        <ErrorState
          title={t("legal.loadError")}
          description={error}
          action={<Button variant="secondary" onClick={() => setAttempt((n) => n + 1)}>{t("common.retry")}</Button>}
        />
      ) : markdown === null ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <article className="flex flex-col gap-3">{parseMarkdown(markdown).map(renderBlock)}</article>
      )}
    </section>
  );
}
