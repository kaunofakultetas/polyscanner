// -----------------------------------------------------------
//  [*] Markdown — the research reports, rendered
//
//  The studies publish their summary and full findings as
//  GitHub-flavoured markdown (headings, numbered findings,
//  nested lists, GFM tables, inline code). react-markdown
//  turns it into React elements — raw HTML in the source is
//  NOT rendered (no dangerouslySetInnerHTML anywhere), so a
//  report can never inject markup — and remark-gfm adds the
//  tables, strikethrough and autolinks.
//
//  Every element is mapped to the house typography below
//  (there is no Tailwind typography plugin): compact
//  headings, readable 14 px body, tables in their own
//  horizontal scroll box with tabular figures, links opening
//  in a new tab.
//
//  Split into (root component last):
//
//    COMPONENTS — element → styled element map
//    Markdown   — the renderer (default export)
//
//  Used by:
//    - StudyReport — study summaries and full reports
// -----------------------------------------------------------

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';


// The house look of each markdown element
const COMPONENTS = {
  h1: ({ children }) => <h2 className="mt-2 mb-3 text-lg font-semibold text-gray-900">{children}</h2>,
  h2: ({ children }) => <h3 className="mt-6 mb-2 text-base font-semibold text-gray-900 border-b border-gray-100 pb-1">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-5 mb-2 text-[15px] font-semibold text-gray-800">{children}</h4>,
  h4: ({ children }) => <h5 className="mt-4 mb-1.5 text-sm font-semibold text-gray-800">{children}</h5>,
  p: ({ children }) => <p className="my-2 text-sm leading-relaxed text-gray-700">{children}</p>,
  ul: ({ children }) => <ul className="my-2 pl-5 list-disc text-sm leading-relaxed text-gray-700 space-y-1">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 pl-5 list-decimal text-sm leading-relaxed text-gray-700 space-y-1.5">{children}</ol>,
  li: ({ children }) => <li className="pl-1">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-gray-900">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">{children}</a>,
  code: ({ children }) => <code className="rounded bg-gray-100 px-1 py-px font-mono text-[12.5px] text-gray-800">{children}</code>,
  pre: ({ children }) => <pre className="my-3 overflow-x-auto rounded-lg bg-gray-50 border border-gray-100 p-3 text-[12.5px]">{children}</pre>,
  blockquote: ({ children }) => <blockquote className="my-3 border-l-4 border-primary/30 pl-3 text-gray-600">{children}</blockquote>,
  hr: () => <hr className="my-5 border-0 border-t border-gray-100" />,
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border border-gray-200">
      <table className="w-full border-collapse text-[12.5px] tabular-nums">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-gray-50">{children}</thead>,
  th: ({ children, style }) => <th style={style} className="px-3 py-1.5 text-left font-semibold text-gray-600 border-b border-gray-200 whitespace-nowrap">{children}</th>,
  td: ({ children, style }) => <td style={style} className="px-3 py-1.5 border-b border-gray-100 text-gray-800 align-top">{children}</td>,
};







// -----------------------------------------------------------
// Markdown (default export)
// -----------------------------------------------------------
//
// `children` is the markdown source string. Anything else —
// a malformed answer's number or object — renders nothing:
// react-markdown throws on a source that is not text, and it
// would take the whole page down with it.
//
// Used by:
//   - StudyReport
// -----------------------------------------------------------

export default function Markdown({ children }) {
  return (
    <div className="min-w-0 break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
        {typeof children === 'string' ? children : ''}
      </ReactMarkdown>
    </div>
  );
}
