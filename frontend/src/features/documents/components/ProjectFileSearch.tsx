import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import toast from "react-hot-toast";
import { Download, ExternalLink, FileText, Search, Sparkles, X } from "lucide-react";
import api from "../../../services/api";
import { ENDPOINTS } from "../../../services/endpoints";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { downloadAuthedFile, openAuthedFile } from "../../../hooks/useAuthedFile";
import { errorMessage } from "../../../utils/errorMessage";
import type { FileSearchHit, FileSearchResponse } from "../../../types/rag";

interface ProjectFileSearchProps {
  projectId: string;
}

const fileUrl = (projectId: string, hit: FileSearchHit) =>
  hit.sourceType === "DOCUMENT"
    ? ENDPOINTS.DOCUMENTS.DOWNLOAD(hit.documentId as string)
    : ENDPOINTS.INGESTION.DOWNLOAD(projectId, hit.ingestedFileId as string);

const Highlighted = ({ text, terms }: { text: string; terms: string[] }) => {
  if (!terms.length) return <>{text}</>;
  const escaped = terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const parts = text.split(new RegExp(`(${escaped.join("|")})`, "gi"));
  return (
    <>
      {parts.map((part, index) =>
        terms.some((term) => term.toLowerCase() === part.toLowerCase())
          ? <mark key={index} className="bg-yellow-200 px-0.5 text-inherit">{part}</mark>
          : <span key={index}>{part}</span>,
      )}
    </>
  );
};

export const ProjectFileSearch = ({ projectId }: ProjectFileSearchProps) => {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<FileSearchResponse | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => { setResult(null); setQuery(""); }, [projectId]);

  const runSearch = async (text: string) => {
    const trimmed = text.trim();
    if (trimmed.length < 2) return;
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setIsSearching(true);
    try {
      const response = await api.rag.search({ projectId, query: trimmed }, current.signal);
      if (!current.signal.aborted) setResult(response);
    } catch (err: any) {
      if (err?.name === "CanceledError" || err?.code === "ERR_CANCELED") return;
      toast.error(errorMessage(err, t("fileSearch.failed", { defaultValue: "Search failed. Try again." })));
    } finally {
      if (controller.current === current) setIsSearching(false);
    }
  };

  const open = async (hit: FileSearchHit, page?: number) => {
    try {
      await openAuthedFile(fileUrl(projectId, hit), page ? `#page=${page}` : "");
    } catch (err) {
      toast.error(errorMessage(err, t("files.download_failed", { defaultValue: "The file could not be downloaded." })));
    }
  };

  const download = async (hit: FileSearchHit) => {
    try {
      await downloadAuthedFile(fileUrl(projectId, hit), hit.title);
    } catch (err) {
      toast.error(errorMessage(err, t("files.download_failed", { defaultValue: "The file could not be downloaded." })));
    }
  };

  return (
    <Card>
      <form
        className="flex flex-col gap-2 sm:flex-row"
        onSubmit={(event) => { event.preventDefault(); void runSearch(query); }}
        role="search"
      >
        <div className="relative flex-1">
          <Sparkles size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-primary" />
          <input
            aria-label={t("fileSearch.placeholder")}
            className="h-10 w-full border border-input bg-background ps-9 pe-9 text-sm outline-none focus:ring-2 focus:ring-primary/40"
            placeholder={t("fileSearch.placeholder")}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          {query && (
            <button
              type="button"
              aria-label={t("fileSearch.clear")}
              className="absolute end-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              onClick={() => { setQuery(""); setResult(null); controller.current?.abort(); setIsSearching(false); }}
            >
              <X size={16} />
            </button>
          )}
        </div>
        <Button type="submit" leftIcon={<Search size={15} />} isLoading={isSearching} disabled={query.trim().length < 2}>
          {t("fileSearch.search")}
        </Button>
      </form>
      <p className="mt-2 text-xs text-muted-foreground">{t("fileSearch.hint")}</p>

      {result && (
        <div className="mt-4 space-y-3">
          <p className="text-sm text-muted-foreground">
            {t("fileSearch.found", { count: result.results.length, ms: result.tookMs })}
            {!result.semantic && ` · ${t("fileSearch.keyword_only")}`}
          </p>
          {result.results.length === 0 && (
            <p className="border border-dashed p-4 text-sm text-muted-foreground">{t("fileSearch.none")}</p>
          )}
          {result.results.map((hit) => (
            <div key={`${hit.sourceType}-${hit.documentId || hit.ingestedFileId}`} className="border p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <button type="button" className="flex min-w-0 items-center gap-2 text-start font-medium hover:underline" onClick={() => open(hit)}>
                  <FileText size={16} className="shrink-0 text-primary" />
                  <span className="truncate"><Highlighted text={hit.title} terms={hit.matchedTerms} /></span>
                </button>
                <div className="flex items-center gap-1">
                  {hit.format && <span className="border px-1.5 py-0.5 text-[11px] uppercase text-muted-foreground">{hit.format}</span>}
                  <Button size="sm" variant="ghost" onClick={() => open(hit)} aria-label={t("fileSearch.open")}><ExternalLink size={14} /></Button>
                  <Button size="sm" variant="ghost" onClick={() => download(hit)} aria-label={t("fileSearch.download")}><Download size={14} /></Button>
                </div>
              </div>
              {hit.snippets.length > 0 && (
                <ul className="mt-2 space-y-1.5">
                  {hit.snippets.map((snippet) => (
                    <li key={snippet.page} className="text-sm">
                      <button type="button" className="me-2 text-xs font-medium text-primary hover:underline" onClick={() => open(hit, snippet.page)}>
                        {t("fileSearch.page", { page: snippet.page })}
                      </button>
                      <span className="text-muted-foreground"><Highlighted text={snippet.snippet} terms={hit.matchedTerms} /></span>
                    </li>
                  ))}
                </ul>
              )}
              {!hit.snippets.length && hit.titleMatch && (
                <p className="mt-1 text-xs text-muted-foreground">{t("fileSearch.title_match")}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
};
