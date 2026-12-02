export type ReportBlock = {
  type: "paragraph" | "note" | "bullet_list" | "numbered_list" | "table" | "key_value_summary";
  text?: string | null;
  items: string[];
  headers: string[];
  rows: string[][];
  source_references: string[];
  uncertainty?: string | null;
};

export type ReportDocument = {
  schema_version: "1";
  language: "ar" | "en";
  direction: "rtl" | "ltr";
  title: string;
  subtitle?: string | null;
  sections: { heading: string; blocks: ReportBlock[] }[];
};

interface Props {
  document: ReportDocument;
  onChange: (document: ReportDocument) => void;
}

export function ReportDocumentEditor({ document, onChange }: Props) {
  const updateSection = (index: number, change: (section: ReportDocument["sections"][number]) => ReportDocument["sections"][number]) => {
    onChange({ ...document, sections: document.sections.map((section, i) => i === index ? change(section) : section) });
  };
  const updateBlock = (sectionIndex: number, blockIndex: number, change: (block: ReportBlock) => ReportBlock) => {
    updateSection(sectionIndex, section => ({ ...section, blocks: section.blocks.map((block, i) => i === blockIndex ? change(block) : block) }));
  };
  const labels = document.language === "ar"
    ? { title: "عنوان التقرير", section: "عنوان القسم", sources: "من نص المهندس", draft: "مسودة قابلة للتحرير" }
    : { title: "Report title", section: "Section heading", sources: "From engineer statement", draft: "Editable draft" };
  return <section className="space-y-4 rounded-lg border bg-background p-4" dir={document.direction} aria-label={labels.draft}>
    <p className="text-sm font-medium">{labels.draft}</p>
    <label className="block text-sm">{labels.title}<input className="mt-1 w-full rounded-md border bg-background p-2 text-base font-semibold" value={document.title} maxLength={180} onChange={event => onChange({ ...document, title: event.target.value })} /></label>
    {document.sections.map((section, sectionIndex) => <div className="space-y-3 border-t pt-3" key={sectionIndex}>
      <label className="block text-sm">{labels.section}<input className="mt-1 w-full rounded-md border bg-background p-2 font-semibold" value={section.heading} maxLength={180} onChange={event => updateSection(sectionIndex, current => ({ ...current, heading: event.target.value }))} /></label>
      {section.blocks.map((block, blockIndex) => <div className="space-y-2" key={blockIndex}>
        {block.type === "paragraph" || block.type === "note" ? <textarea className="min-h-28 w-full rounded-md border bg-background p-2 text-sm" value={block.text || ""} onChange={event => updateBlock(sectionIndex, blockIndex, current => ({ ...current, text: event.target.value }))} /> : null}
        {block.type === "bullet_list" || block.type === "numbered_list" ? block.items.map((item, itemIndex) => <input key={itemIndex} className="w-full rounded-md border bg-background p-2 text-sm" value={item} onChange={event => updateBlock(sectionIndex, blockIndex, current => ({ ...current, items: current.items.map((value, i) => i === itemIndex ? event.target.value : value) }))} />) : null}
        {block.type === "table" || block.type === "key_value_summary" ? <div className="overflow-x-auto"><table className="w-full border-collapse text-sm"><thead><tr>{block.headers.map((header, column) => <th className="border p-1" key={column}><input className="w-full bg-background font-semibold" value={header} onChange={event => updateBlock(sectionIndex, blockIndex, current => ({ ...current, headers: current.headers.map((value, i) => i === column ? event.target.value : value) }))} /></th>)}</tr></thead><tbody>{block.rows.map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, column) => <td className="border p-1" key={column}><textarea className="min-h-16 w-full bg-background" value={cell} onChange={event => updateBlock(sectionIndex, blockIndex, current => ({ ...current, rows: current.rows.map((values, i) => i === rowIndex ? values.map((value, j) => j === column ? event.target.value : value) : values) }))} /></td>)}</tr>)}</tbody></table></div> : null}
        {block.uncertainty ? <p className="text-xs text-amber-700" dir="auto">{block.uncertainty}</p> : null}
        {block.source_references.length ? <details className="text-xs text-muted-foreground"><summary>{labels.sources}</summary><ul>{block.source_references.map((source, index) => <li key={index} dir="auto">{source}</li>)}</ul></details> : null}
      </div>)}
    </div>)}
  </section>;
}
