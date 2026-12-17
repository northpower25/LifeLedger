import type { FhirResource } from "./api";

export type DocumentAttachment = {
  contentType: "application/pdf" | "image/png" | "text/plain";
  title: string;
  data: string;
};

export type DocumentPreview =
  | { kind: "pdf" | "image"; url: string }
  | { kind: "text"; text: string };

export function documentContentType(file: Pick<File, "name" | "type">): DocumentAttachment["contentType"] | undefined {
  if (file.type === "application/pdf" || file.type === "image/png" || file.type === "text/plain") {
    return file.type;
  }
  if (file.type !== "" && file.type !== "application/octet-stream") return undefined;
  const extension = file.name.split(".").pop()?.toLowerCase();
  if (extension === "pdf") return "application/pdf";
  if (extension === "png") return "image/png";
  if (extension === "txt") return "text/plain";
  return undefined;
}

export function documentTitleForContentType(
  title: string,
  contentType: DocumentAttachment["contentType"],
): string {
  const extension = {
    "application/pdf": "pdf",
    "image/png": "png",
    "text/plain": "txt",
  }[contentType];
  const normalized = title.trim();
  const suffix = normalized.match(/\.(pdf|png|txt)$/i);
  if (!suffix) return normalized;
  const stem = normalized.slice(0, -suffix[0].length);
  return stem ? `${stem}.${extension}` : extension;
}

export function getDocumentAttachment(resource: FhirResource): DocumentAttachment | undefined {
  if (resource.resourceType !== "DocumentReference" || !Array.isArray(resource.content)) {
    return undefined;
  }
  const first = resource.content[0];
  if (typeof first !== "object" || first === null || !("attachment" in first)) {
    return undefined;
  }
  const attachment = first.attachment;
  if (typeof attachment !== "object" || attachment === null) return undefined;
  if (
    !("contentType" in attachment) ||
    !("title" in attachment) ||
    !("data" in attachment) ||
    typeof attachment.title !== "string" ||
    typeof attachment.data !== "string" ||
    (attachment.contentType !== "application/pdf" &&
      attachment.contentType !== "image/png" &&
      attachment.contentType !== "text/plain")
  ) {
    return undefined;
  }
  return {
    contentType: attachment.contentType,
    title: attachment.title,
    data: attachment.data,
  };
}

export function createDocumentPreview(attachment: DocumentAttachment): DocumentPreview {
  const bytes = Uint8Array.from(atob(attachment.data), (character) => character.charCodeAt(0));
  if (attachment.contentType === "text/plain") {
    return {
      kind: "text",
      text: new TextDecoder("utf-8", { fatal: true }).decode(bytes),
    };
  }
  const kind = attachment.contentType === "application/pdf" ? "pdf" : "image";
  return {
    kind,
    url: URL.createObjectURL(new Blob([bytes], { type: attachment.contentType })),
  };
}

export function releaseDocumentPreview(preview: DocumentPreview): void {
  if (preview.kind !== "text") URL.revokeObjectURL(preview.url);
}
