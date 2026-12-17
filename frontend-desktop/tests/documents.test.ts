import assert from "node:assert/strict";
import { test } from "node:test";
import {
  createDocumentPreview,
  documentContentType,
  documentTitleForContentType,
  getDocumentAttachment,
  releaseDocumentPreview,
} from "../src/documents.ts";

test("recognizes supported extensions when Windows does not report a MIME type", () => {
  assert.equal(documentContentType({ name: "test.PDF", type: "" }), "application/pdf");
  assert.equal(documentContentType({ name: "test.png", type: "application/octet-stream" }), "image/png");
  assert.equal(documentContentType({ name: "test.txt", type: "" }), "text/plain");
  assert.equal(documentContentType({ name: "test.pdf", type: "text/html" }), undefined);
  assert.equal(documentContentType({ name: "test.exe", type: "" }), undefined);
});

test("normalizes document titles to the detected content type", () => {
  assert.equal(
    documentTitleForContentType("scan.pdf", "image/png"),
    "scan.png",
  );
  assert.equal(
    documentTitleForContentType("scan.PNG", "image/png"),
    "scan.png",
  );
  assert.equal(
    documentTitleForContentType("medical report", "application/pdf"),
    "medical report",
  );
});

test("extracts a document attachment from a timeline resource", () => {
  assert.deepEqual(
    getDocumentAttachment({
      resourceType: "DocumentReference",
      id: "document-1",
      content: [{ attachment: {
        contentType: "text/plain",
        title: "Synthetic note",
        data: btoa("synthetic text"),
      } }],
    }),
    {
      contentType: "text/plain",
      title: "Synthetic note",
      data: btoa("synthetic text"),
    },
  );
  assert.equal(getDocumentAttachment({ resourceType: "Patient", id: "patient-1" }), undefined);
});

test("creates safe UTF-8 text previews", () => {
  const preview = createDocumentPreview({
    contentType: "text/plain",
    title: "Synthetic note",
    data: btoa("<script>synthetic</script>"),
  });
  assert.deepEqual(preview, {
    kind: "text",
    text: "<script>synthetic</script>",
  });
});

test("creates and releases a PDF preview URL", async () => {
  const preview = createDocumentPreview({
    contentType: "application/pdf",
    title: "Synthetic PDF",
    data: btoa("%PDF-1.7\nsynthetic"),
  });
  assert.equal(preview.kind, "pdf");
  if (preview.kind !== "pdf") throw new Error("expected PDF preview");
  try {
    const response = await fetch(preview.url);
    assert.equal(response.headers.get("content-type"), "application/pdf");
    assert.equal(await response.text(), "%PDF-1.7\nsynthetic");
  } finally {
    releaseDocumentPreview(preview);
  }
});

test("creates and releases a PNG preview URL", async () => {
  const png = Uint8Array.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const preview = createDocumentPreview({
    contentType: "image/png",
    title: "Synthetic image",
    data: btoa(String.fromCharCode(...png)),
  });
  assert.equal(preview.kind, "image");
  if (preview.kind !== "image") throw new Error("expected image preview");
  try {
    const response = await fetch(preview.url);
    assert.equal(response.headers.get("content-type"), "image/png");
    assert.deepEqual(new Uint8Array(await response.arrayBuffer()), png);
  } finally {
    releaseDocumentPreview(preview);
  }
});
