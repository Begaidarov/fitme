"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "@/lib/api";
import type { UploadOut } from "@/lib/types";

export type UploadItem = {
  key: string;
  name: string;
  previewUrl: string;
  status: "uploading" | "done" | "error";
  progress: number;
  uploadId?: string;
  error?: string;
};

const ACCEPTED = ["image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"];
const ACCEPTED_EXT = /\.(jpe?g|png|webp|heic|heif)$/i;

export function useUploads(kind: UploadOut["kind"], max: number, maxMb: number) {
  const [items, setItems] = useState<UploadItem[]>([]);
  const itemsRef = useRef<UploadItem[]>([]);
  const urls = useRef<string[]>([]);

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  useEffect(() => {
    const created = urls.current;
    return () => created.forEach((u) => URL.revokeObjectURL(u));
  }, []);

  const patch = useCallback((key: string, data: Partial<UploadItem>) => {
    setItems((prev) => prev.map((it) => (it.key === key ? { ...it, ...data } : it)));
  }, []);

  const add = useCallback(
    (files: FileList | File[]) => {
      const room = Math.max(0, max - itemsRef.current.length);
      const accepted = Array.from(files).slice(0, room);
      const created: UploadItem[] = [];
      const toUpload: [string, File][] = [];

      for (const file of accepted) {
        const key = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
        // Most browsers cannot preview HEIC — the file name is shown instead.
        const isHeic = /heic|heif/i.test(file.type) || /\.(heic|heif)$/i.test(file.name);
        const previewUrl = isHeic ? "" : URL.createObjectURL(file);
        if (previewUrl) urls.current.push(previewUrl);
        const base: UploadItem = { key, name: file.name, previewUrl, status: "uploading", progress: 0 };

        if (!ACCEPTED.includes(file.type) && !ACCEPTED_EXT.test(file.name)) {
          created.push({ ...base, status: "error", error: "Нужен jpg, png, webp или heic" });
        } else if (file.size > maxMb * 1024 * 1024) {
          created.push({ ...base, status: "error", error: `Больше ${maxMb} МБ` });
        } else {
          created.push(base);
          toUpload.push([key, file]);
        }
      }
      itemsRef.current = [...itemsRef.current, ...created];
      setItems(itemsRef.current);

      for (const [key, file] of toUpload) {
        api
          .upload(file, kind, (progress) => patch(key, { progress }))
          .then((res) => patch(key, { status: "done", progress: 100, uploadId: res.id }))
          .catch((err: unknown) =>
            patch(key, {
              status: "error",
              error: err instanceof ApiError ? err.message : "Не удалось загрузить",
            }),
          );
      }
    },
    [kind, max, maxMb, patch],
  );

  const remove = useCallback((key: string) => {
    itemsRef.current = itemsRef.current.filter((it) => it.key !== key);
    setItems((prev) => prev.filter((it) => it.key !== key));
  }, []);

  const ids = items.filter((it) => it.status === "done" && it.uploadId).map((it) => it.uploadId!);
  const busy = items.some((it) => it.status === "uploading");
  const failed = items.some((it) => it.status === "error");

  return { items, add, remove, ids, busy, failed };
}
