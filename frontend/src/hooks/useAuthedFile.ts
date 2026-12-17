import { useEffect, useState } from "react";
import axiosInstance from "../services/axios";

const fetchBlob = async (url: string): Promise<Blob> => {
  const response = await axiosInstance.get<Blob>(url, { responseType: "blob" });
  return response.data;
};

export interface AuthedFile {
  objectUrl: string | null;
  loading: boolean;
  error: boolean;
}

export const useAuthedFile = (url: string | null | undefined): AuthedFile => {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(Boolean(url));
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!url) {
      setObjectUrl(null);
      setLoading(false);
      setError(false);
      return;
    }

    let cancelled = false;
    let created: string | null = null;

    setLoading(true);
    setError(false);

    fetchBlob(url)
      .then((blob) => {
        if (cancelled) return;
        created = URL.createObjectURL(blob);
        setObjectUrl(created);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [url]);

  return { objectUrl, loading, error };
};

export const downloadAuthedFile = async (
  url: string,
  filename: string,
): Promise<void> => {
  const blob = await fetchBlob(url);
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
};

export const openAuthedFile = async (
  url: string,
  fragment = "",
): Promise<void> => {
  const blob = await fetchBlob(url);
  const objectUrl = URL.createObjectURL(blob);
  window.open(`${objectUrl}${fragment}`, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
};
